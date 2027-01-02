"""Install only the Sori Depot skill and a local pointer to this checkout."""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "skills" / "foley"
FILES = ("SKILL.md", "agents/openai.yaml", "scripts/run.py")
MARKER = "foley-install.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--update", action="store_true", help="Refresh a managed installation")
    args = parser.parse_args()
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser()
    dest = home.resolve() / "skills" / "foley"
    marker = dest / MARKER
    if not (ROOT / "sfx.py").is_file():
        parser.error("Run this installer from a complete Sori Depot checkout.")
    if dest.resolve() == SOURCE or dest.is_symlink():
        parser.error("The target must be separate from the source and not a symlink.")
    if dest.exists():
        if not args.update:
            parser.error(f"{dest} already exists. Use --update only for a managed installation.")
        if not marker.is_file() or marker.is_symlink():
            parser.error(f"Unmanaged skill at {dest}. Back it up outside skills before installing.")
        if json.loads(marker.read_text(encoding="utf8")).get("installer") != "foley-v1":
            parser.error("Unknown skill installation. No files changed.")
    elif args.update:
        parser.error("No installed skill. Run without --update.")
    config = {"installer": "foley-v1", "checkout": str(ROOT), "python": sys.executable}
    if os.getenv("FOLEY_HOME"):
        config["home"] = str(Path(os.environ["FOLEY_HOME"]).expanduser().resolve())
    payload = {name: (SOURCE / name).read_bytes() for name in FILES}
    payload[MARKER] = json.dumps(config, indent=2).encode()
    for name in payload:
        target = dest / name
        if target.is_symlink() or not target.resolve().is_relative_to(dest.resolve()):
            parser.error(f"Unexpected link at {target}")
    dest.mkdir(parents=True, exist_ok=args.update)
    for name, data in payload.items():
        target = dest / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    print(f"Installed $foley in {dest}")


if __name__ == "__main__":
    main()
