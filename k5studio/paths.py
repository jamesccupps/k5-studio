"""Where preferences, profiles and backups live."""
import os
import sys
from pathlib import Path


def data_dir():
    """%APPDATA%\\K5 Studio when installed; the app's own folder when portable or run from source."""
    if getattr(sys, "frozen", False):
        here = Path(sys.executable).resolve().parent
        if (here / "portable.txt").is_file():
            return here
        return Path(os.environ.get("APPDATA") or Path.home()) / "K5 Studio"
    return Path(__file__).resolve().parent.parent


def write_safely(path, text):
    """Replace a file in one step, so a crash or a full disk can't leave half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
