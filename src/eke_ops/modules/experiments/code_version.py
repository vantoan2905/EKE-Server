import os
import subprocess
from functools import cache
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


@cache
def code_version() -> str:
    """Identify the backend build: CODE_VERSION, else the git commit, else the package."""
    if configured := os.environ.get("CODE_VERSION"):
        return configured
    try:
        commit = subprocess.run(
            ["git", "describe", "--always", "--dirty", "--abbrev=12"],
            cwd=Path(__file__).resolve().parent,
            capture_output=True,
            text=True,
            timeout=5,
            check=True,
        ).stdout.strip()
        if commit:
            return f"git:{commit}"
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        return f"eke-ops:{version('eke-ops')}"
    except PackageNotFoundError:
        return "unknown"
