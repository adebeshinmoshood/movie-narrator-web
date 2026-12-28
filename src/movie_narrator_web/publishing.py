"""Server-side OAuth and direct video publishing integrations.

Tokens are encrypted at rest. Configure MN_PUBLISH_TOKEN_KEY with a Fernet key
and MN_PUBLISH_STATE_SECRET with a long random secret before enabling OAuth.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path
from urllib.parse import urlencode

import requests
from cryptography.fernet import Fernet, InvalidToken


def _public_base() -> str:
    return os.getenv("MN_PUBLIC_BASE_URL", "http://127.0.0.1:8760").rstrip("/")


def callback_url(platform: str) -> str:
    return f"{_public_base()}/api/publishing/oauth/{platform}/callback"


def _fernet() -> Fernet:
    key = os.getenv("MN_PUBLISH_TOKEN_KEY", "").strip()
    if not key:
        raise RuntimeError("MN_PUBLISH_TOKEN_KEY is required to encrypt publishing account tokens.")
    try:
        return Fernet(key.encode("ascii"))
    except Exception as exc:
        raise RuntimeError("MN_PUBLISH_TOKEN_KEY must be a valid Fernet key.") from exc


def _token_path() -> Path:
    path = Path(os.getenv("MN_PUBLISH_TOKEN_FILE", str(Path.home() / ".movie-narrator" / "publishing" / "tokens.enc")))
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _load_tokens() -> dict:
    path = _token_path()
    if not path.is_file():
        return {}
    try:
        raw = _fernet().decrypt(path.read_bytes())
        data = json.loads(raw.decode("utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, InvalidToken, ValueError, UnicodeError) as exc:
        raise RuntimeError("Stored publishing tokens could not be decrypted. Check MN_PUBLISH_TOKEN_KEY; tokens were not overwritten.") from exc


def _save_tokens(data: dict) -> None:
    path = _token_path()
    encrypted = _fernet().encrypt(json.dumps(data, separators=(",", ":")).encode("utf-8"))
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_bytes(encrypted)
    try:
        os.chmod(temporary, 0o600)
    except OSError:
        pass
    os.replace(temporary, path)


def _state_secret() -> bytes:
    secret = os.getenv("MN_PUBLISH_STATE_SECRET", "").encode("utf-8")
    if len(secret) < 32:
        raise RuntimeError("MN_PUBLISH_STATE_SECRET must contain at least 32 characters.")
    return secret


def create_state(platform: str) -> str:
    payload = f"{platform}:{int(time.time())}:{secrets.token_urlsafe(24)}"
    signature = hmac.new(_state_secret(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def verify_state(state: str, platform: str, browser_cookie: str = "") -> None:
    try:
        payload, signature = state.rsplit(".", 1)
        parts = payload.split(":", 2)
        issued = int(parts[1])
    except (ValueError, IndexError) as exc:
        raise RuntimeError("Invalid OAuth state. Restart account authorization.") from exc
    expected = hmac.new(_state_secret(), payload.encode(), hashlib.sha256).hexdigest()
    # The signed, random, time-limited state is the CSRF protection.
    # Do not require a browser cookie: OAuth callbacks may arrive without it.
    if (not hmac.compare_digest(signature, expected) or parts[0] != platform
            or abs(time.time() - issued) > 600):
        raise RuntimeError("OAuth state expired or did not match this browser session. Restart account authorization.")


def credentials_configured(platform: str) -> bool:
    try:
        _fernet()
        common = len(os.getenv("MN_PUBLISH_STATE_SECRET", "")) >= 32 and len(os.getenv("MN_PUBLISH_ACTION_KEY", "")) >= 32
    except RuntimeError:
        common = False
    if platform == "youtube":
        return common and bool(os.getenv("MN_YOUTUBE_CLIENT_ID") and os.getenv("MN_YOUTUBE_CLIENT_SECRET"))
    return common and bool(os.getenv("MN_TIKTOK_CLIENT_KEY") and os.getenv("MN_TIKTOK_CLIENT_SECRET"))


def connected(platform: str) -> bool:
    item = _load_tokens().get(platform, {})
    return bool(item.get("refresh_token") or item.get("access_token"))


def authorization_url(platform: str) -> str:
    state = create_state(platform)
    redirect = callback_url(platform)
    if platform == "youtube":
        params = {
            "client_id": os.environ["MN_YOUTUBE_CLIENT_ID"], "redirect_uri": redirect,
            "response_type": "code", "scope": "https://www.googleapis.com/auth/youtube.upload",
            "access_type": "offline", "prompt": "consent", "include_granted_scopes": "true", "state": state,
        }
        return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)
    params = {
        "client_key": os.environ["MN_TIKTOK_CLIENT_KEY"], "redirect_uri": redirect,
        "response_type": "code", "scope": "user.info.basic,video.publish", "state": state,
    }
    return "https://www.tiktok.com/v2/auth/authorize/?" + urlencode(params)


def exchange_code(platform: str, code: str) -> None:
    redirect = callback_url(platform)
    if platform == "youtube":
        response = requests.post("https://oauth2.googleapis.com/token", data={
            "code": code, "client_id": os.environ["MN_YOUTUBE_CLIENT_ID"],
            "client_secret": os.environ["MN_YOUTUBE_CLIENT_SECRET"], "redirect_uri": redirect,
            "grant_type": "authorization_code",
        }, timeout=30)
    else:
        response = requests.post("https://open.tiktokapis.com/v2/oauth/token/", data={
            "client_key": os.environ["MN_TIKTOK_CLIENT_KEY"],
            "client_secret": os.environ["MN_TIKTOK_CLIENT_SECRET"], "code": code,
            "grant_type": "authorization_code", "redirect_uri": redirect,
        }, headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30)
    response.raise_for_status()
    payload = response.json()
    if platform == "tiktok":
        if payload.get("error") not in (None, "ok"):
            raise RuntimeError(payload.get("error_description") or payload.get("error") or "TikTok authorization failed")
        payload = payload.get("data", payload)
    payload["expires_at"] = time.time() + int(payload.get("expires_in", 3600))
    tokens = _load_tokens()
    tokens[platform] = payload
    _save_tokens(tokens)


def _access_token(platform: str) -> str:
    tokens = _load_tokens()
    item = tokens.get(platform) or {}
    if float(item.get("expires_at", 0) or 0) > time.time() + 60 and item.get("access_token"):
        return str(item["access_token"])
    refresh = item.get("refresh_token")
    if not refresh:
        raise RuntimeError(f"{platform.title()} is not connected. Authorize the account first.")
    if platform == "youtube":
        response = requests.post("https://oauth2.googleapis.com/token", data={
            "client_id": os.environ["MN_YOUTUBE_CLIENT_ID"],
            "client_secret": os.environ["MN_YOUTUBE_CLIENT_SECRET"],
            "refresh_token": refresh, "grant_type": "refresh_token",
        }, timeout=30)
    else:
        response = requests.post("https://open.tiktokapis.com/v2/oauth/token/", data={
            "client_key": os.environ["MN_TIKTOK_CLIENT_KEY"],
            "client_secret": os.environ["MN_TIKTOK_CLIENT_SECRET"],
            "grant_type": "refresh_token", "refresh_token": refresh,
        }, headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30)
    response.raise_for_status()
    refreshed = response.json()
    if platform == "tiktok":
        if refreshed.get("error") not in (None, "ok"):
            raise RuntimeError(refreshed.get("error_description") or "TikTok token refresh failed")
        refreshed = refreshed.get("data", refreshed)
    refreshed.setdefault("refresh_token", refresh)
    refreshed["expires_at"] = time.time() + int(refreshed.get("expires_in", 3600))
    tokens[platform] = refreshed
    _save_tokens(tokens)
    return str(refreshed["access_token"])


def youtube_upload(video: Path, title: str, description: str, tags: list[str], privacy: str = "private") -> dict:
    token = _access_token("youtube")
    size = video.stat().st_size
    mime = "video/mp4" if video.suffix.lower() == ".mp4" else "application/octet-stream"
    metadata = {"snippet": {"title": title[:100], "description": description, "tags": tags[:500]},
                "status": {"privacyStatus": privacy}}
    start = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": mime},
        json=metadata, timeout=60,
    )
    start.raise_for_status()
    upload_url = start.headers.get("Location")
    if not upload_url:
        raise RuntimeError("YouTube did not return a resumable upload URL.")
    with video.open("rb") as handle:
        uploaded = requests.put(upload_url, data=handle, headers={"Content-Type": mime, "Content-Length": str(size)}, timeout=(60, 3600))
    uploaded.raise_for_status()
    return uploaded.json()


def tiktok_creator_info() -> dict:
    token = _access_token("tiktok")
    response = requests.post("https://open.tiktokapis.com/v2/post/publish/creator_info/query/",
                             headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
                             json={}, timeout=30)
    response.raise_for_status()
    payload = response.json()
    if payload.get("error", {}).get("code") != "ok":
        raise RuntimeError(payload.get("error", {}).get("message", "TikTok creator info request failed"))
    return payload.get("data", {})


def tiktok_upload(video: Path, caption: str, privacy: str) -> dict:
    token = _access_token("tiktok")
    creator = tiktok_creator_info()
    allowed = creator.get("privacy_level_options") or []
    if privacy not in allowed:
        raise RuntimeError("Choose a TikTok privacy level returned by the creator-info endpoint.")
    size = video.stat().st_size
    chunk_size = min(max(10 * 1024 * 1024, size), 64 * 1024 * 1024)
    chunks = (size + chunk_size - 1) // chunk_size
    init = requests.post("https://open.tiktokapis.com/v2/post/publish/video/init/",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
        json={"post_info": {"title": caption[:2200], "privacy_level": privacy,
                             "disable_duet": False, "disable_comment": False, "disable_stitch": False},
              "source_info": {"source": "FILE_UPLOAD", "video_size": size,
                              "chunk_size": chunk_size, "total_chunk_count": chunks}}, timeout=30)
    init.raise_for_status()
    payload = init.json()
    if payload.get("error", {}).get("code") != "ok":
        raise RuntimeError(payload.get("error", {}).get("message", "TikTok post initialization failed"))
    data = payload["data"]
    with video.open("rb") as handle:
        for index in range(chunks):
            start = index * chunk_size
            body = handle.read(min(chunk_size, size - start))
            end = start + len(body) - 1
            result = requests.put(data["upload_url"], data=body, headers={
                "Content-Type": "video/mp4", "Content-Length": str(len(body)),
                "Content-Range": f"bytes {start}-{end}/{size}",
            }, timeout=(60, 600))
            result.raise_for_status()
    return {"publish_id": data.get("publish_id"), "status": "upload_submitted"}


def platform_status() -> dict:
    result = {}
    for platform in ("youtube", "tiktok"):
        configured = credentials_configured(platform)
        is_connected = False
        if configured:
            try:
                is_connected = connected(platform)
            except RuntimeError:
                is_connected = False
        result[platform] = {"configured": configured, "connected": is_connected,
                            "upload_enabled": configured and is_connected}
    return result


def tiktok_publish_status(publish_id: str) -> dict:
    token = _access_token("tiktok")
    response = requests.post("https://open.tiktokapis.com/v2/post/publish/status/fetch/",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"},
        json={"publish_id": publish_id}, timeout=30)
    response.raise_for_status()
    payload = response.json()
    if payload.get("error", {}).get("code") != "ok":
        raise RuntimeError(payload.get("error", {}).get("message", "TikTok status lookup failed"))
    return payload.get("data", {})
