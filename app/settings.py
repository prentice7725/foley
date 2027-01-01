"""Data lives outside the checkout, namespaced by the resolved library root."""

import hashlib, os, sys
from pathlib import Path

project = Path(__file__).resolve().parents[1]
assets = project / "assets"
web = project / "web"
default = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".local" / "share")) / "Foley"
home = Path(os.environ.get("FOLEY_HOME", default)).expanduser().resolve()
models = home / "models"
root = Path(os.environ.get("FOLEY_ROOT", ".")).expanduser().resolve()
library_id = hashlib.sha256(os.fsencode(os.path.normcase(str(root)))).hexdigest()[:24]
base = home / "libraries" / library_id


def native(path):
    s = str(path)
    if sys.platform != "win32" or s.startswith("\\\\?\\"):
        return s
    return "\\\\?\\UNC\\" + s[2:] if s.startswith("\\\\") else "\\\\?\\" + s


def source(relative):
    parts = relative.split("\\")
    if any(part in ("", ".", "..") or "/" in part or ":" in part for part in parts):
        raise ValueError("Invalid media path")
    path = root.joinpath(*parts).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Outside the library")
    return native(path)
