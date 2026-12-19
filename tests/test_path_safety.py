from pathlib import Path

import pytest

from movie_narrator_web.path_safety import resolve_managed_file


def test_resolve_managed_file_accepts_file_inside_root(tmp_path: Path):
    root = tmp_path / "output"
    root.mkdir()
    target = root / "video.mp4"
    target.write_bytes(b"video")

    assert resolve_managed_file(target, [root]) == target.resolve()


def test_resolve_managed_file_rejects_outside_file(tmp_path: Path):
    root = tmp_path / "output"
    root.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("secret")

    with pytest.raises(ValueError):
        resolve_managed_file(outside, [root])


def test_resolve_managed_file_rejects_symlink_escape(tmp_path: Path):
    root = tmp_path / "output"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret")
    link = root / "linked.txt"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Symlinks are unavailable on this platform")

    with pytest.raises(ValueError):
        resolve_managed_file(link, [root])
