"""Minimal .env loader, so the project needs no third-party packages."""
import os
from pathlib import Path


def load_env(path):
    """Read KEY=VALUE lines from `path` into os.environ.

    Variables that are already set (for example CI secrets) are not overwritten.
    """
    env_file = Path(path)
    if not env_file.exists():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))
