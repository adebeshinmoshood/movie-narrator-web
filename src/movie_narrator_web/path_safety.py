# SPDX-FileCopyrightText: 2026 zcbacxc
# SPDX-License-Identifier: AGPL-3.0-or-later

"""Path validation for files exposed by local studio endpoints."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable


def resolve_managed_file(candidate: str | Path, roots: Iterable[Path]) -> Path:
    """Resolve an existing regular file strictly beneath one managed root.

    Symlinks are rejected at every component so a path inside a managed
    directory cannot redirect reads, renames, or deletes outside that root.
    """
    raw = Path(candidate).expanduser()
    if not raw.is_absolute():
        raise ValueError("An absolute managed-file path is required")

    for configured_root in roots:
        root = Path(configured_root).expanduser().resolve()
        try:
            lexical = Path(raw)
            relative = lexical.relative_to(root)
        except ValueError:
            # Also support paths whose spelling contains a non-canonical root.
            try:
                relative = raw.resolve(strict=False).relative_to(root)
            except (OSError, ValueError):
                continue

        current = root
        if current.is_symlink():
            continue
        unsafe = False
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                unsafe = True
                break
        if unsafe:
            continue
        try:
            resolved = raw.resolve(strict=True)
            resolved.relative_to(root)
        except (OSError, ValueError):
            continue
        if resolved.is_file():
            return resolved

    raise ValueError("File is outside the managed library or is not a regular file")
