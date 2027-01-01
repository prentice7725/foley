"""Exercise the installed skill from a different project without touching real Codex settings."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_portable import REPO, fixture


class Skill(unittest.TestCase):
    def test_install_and_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "게임 프로젝트"
            project.mkdir()
            sounds = root / "효과음 모음"
            fixture(sounds)
            home = root / "codex home"
            cache = root / "foley data"
            env = dict(os.environ, CODEX_HOME=str(home), FOLEY_HOME=str(cache))
            env.pop("FOLEY_ROOT", None)
            skill = home / "skills" / "foley"
            installer = REPO / "install_skill.py"
            runner = skill / "scripts" / "run.py"

            def invoke(script, *args, ok=True):
                result = subprocess.run(
                    [sys.executable, script, *args], env=env, capture_output=True, cwd=project
                )
                self.assertEqual(result.returncode == 0, ok, (result.stdout, result.stderr))
                return result.stdout

            invoke(REPO / "foley.py", sounds, "--basic", "--index-only")
            invoke(installer)
            invoke(installer, ok=False)
            invoke(installer, "--update")
            env.pop("FOLEY_HOME")
            self.assertEqual(json.loads(invoke(runner, "status"))["files"], 6)
            item = json.loads(invoke(runner, "--folder", sounds, "search", "cat"))["results"][0]
            invoke(runner, "preview", item["id"], "--out", "scratch/demo.wav")
            self.assertTrue((project / "scratch/demo.wav").is_file())
            invoke(runner, "copy", item["id"], "--out", "assets/cat.wav")
            self.assertEqual(
                (project / "assets/cat.wav").read_bytes(),
                (sounds / "소리 모음/cat_meow_1.wav").read_bytes(),
            )
            invoke(runner, "copy", item["id"], "--out", "assets/cat.wav", ok=False)
            env["CODEX_HOME"] = str(root / "other")
            personal = root / "other/skills/foley/SKILL.md"
            personal.parent.mkdir(parents=True)
            personal.write_text("personal")
            invoke(installer, ok=False)
            invoke(installer, "--update", ok=False)
            self.assertEqual(personal.read_text(), "personal")
