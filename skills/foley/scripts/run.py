"""Forward arguments to the installed Sori Depot CLI, keeping the caller's working directory."""

import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    skill = Path(__file__).resolve().parents[1]
    marker = skill / "foley-install.json"
    config = json.loads(marker.read_text(encoding="utf8")) if marker.is_file() else {}
    repo = Path(config.get("checkout", skill.parents[1]))
    cli = repo / "sfx.py"
    if not cli.is_file():
        raise SystemExit(
            "Sori Depot checkout missing. Run python install_skill.py from the clone "
            "(use --update if already installed)."
        )
    venv = repo / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    python = venv if venv.is_file() else config.get("python", sys.executable)
    env = os.environ.copy()
    if config.get("home") and not env.get("FOLEY_HOME"):
        env["FOLEY_HOME"] = config["home"]
    return subprocess.call([python, "-E", "-B", cli, *sys.argv[1:]], env=env)


if __name__ == "__main__":
    sys.exit(main())
