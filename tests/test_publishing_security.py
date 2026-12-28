import importlib.util
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

MODULE_PATH = Path(__file__).parents[1] / "src" / "movie_narrator_web" / "publishing.py"
spec = importlib.util.spec_from_file_location("mn_publishing_security_test", MODULE_PATH)
publishing = importlib.util.module_from_spec(spec)
spec.loader.exec_module(publishing)


def test_oauth_state_is_bound_to_platform_and_browser_cookie(monkeypatch):
    monkeypatch.setenv("MN_PUBLISH_STATE_SECRET", "s" * 48)
    state = publishing.create_state("youtube")
    cookie = state.rsplit(".", 1)[-1]
    publishing.verify_state(state, "youtube", cookie)
    with pytest.raises(RuntimeError):
        publishing.verify_state(state, "tiktok", cookie)
    with pytest.raises(RuntimeError):
        publishing.verify_state(state, "youtube", "not-the-cookie")


def test_tokens_are_encrypted_at_rest(monkeypatch, tmp_path):
    token_file = tmp_path / "tokens.enc"
    monkeypatch.setenv("MN_PUBLISH_TOKEN_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("MN_PUBLISH_TOKEN_FILE", str(token_file))
    publishing._save_tokens({"youtube": {"access_token": "secret-access-token"}})
    stored = token_file.read_bytes()
    assert b"secret-access-token" not in stored
    assert publishing._load_tokens()["youtube"]["access_token"] == "secret-access-token"


def test_invalid_encryption_key_disables_publishing(monkeypatch):
    monkeypatch.setenv("MN_PUBLISH_TOKEN_KEY", "not-a-fernet-key")
    monkeypatch.setenv("MN_PUBLISH_STATE_SECRET", "s" * 48)
    monkeypatch.setenv("MN_YOUTUBE_CLIENT_ID", "client")
    monkeypatch.setenv("MN_YOUTUBE_CLIENT_SECRET", "secret")
    assert publishing.credentials_configured("youtube") is False
