"""Unit & integration tests for zxc.V0ice v3 (stdlib unittest)."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from zxc_voice import VERSION
from zxc_voice.axes import (
    PRESETS,
    clamp_axis,
    compile_markdown_block,
    compile_system_prompt,
    detect_matching_preset,
    render_preview_sample,
)
from zxc_voice.config import load_config, save_config
from zxc_voice.injector import inject_all, rollback_last


REPO_ROOT = Path(__file__).resolve().parent.parent


class TestAxes(unittest.TestCase):
    def test_clamp_axis_bounds(self) -> None:
        self.assertEqual(clamp_axis(0, "brevity"), 0)
        self.assertEqual(clamp_axis(100, "brevity"), 100)
        self.assertEqual(clamp_axis(49.6, "brevity"), 50)
        for bad in (-1, 101, True, "50"):
            with self.assertRaises(ValueError):
                clamp_axis(bad, "brevity")

    def test_compile_handles_backslash_and_presets(self) -> None:
        for name, spec in PRESETS.items():
            axes = spec["axes"]
            self.assertEqual(detect_matching_preset(axes), name)
            md = compile_markdown_block(axes, owner="Vasya\\1", version=VERSION)
            self.assertIn("ZXC-VOICE-PROFILE:START", md)
            self.assertIn("Vasya\\1's", md)
            prompt = compile_system_prompt(axes, owner="Marat", ui_lang="ru", version=VERSION)
            self.assertIn("TARGET: Marat", prompt)
            self.assertIn("Russian UI paths", prompt)
            self.assertTrue(render_preview_sample(axes))


class TestSandboxIntegration(unittest.TestCase):
    def _env(self, fake_home: Path) -> dict:
        cfg_dir = fake_home / ".config" / "zxc-voice"
        return {
            **os.environ,
            "HOME": str(fake_home),
            "ZXC_VOICE_HOME": str(cfg_dir),
            "ZXC_VOICE_CONFIG": str(cfg_dir / "config.json"),
            "NO_COLOR": "1",
            "PYTHONPATH": str(REPO_ROOT),
        }

    def test_inject_conflict_force_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home = root / "home"
            (home / ".codex").mkdir(parents=True)
            agents_md = home / ".codex" / "AGENTS.md"
            original = "# Codex Rules\n\nKeep this untouched.\n"
            agents_md.write_text(original, encoding="utf-8")

            # Save custom config under temp HOME
            old_env = os.environ.copy()
            try:
                os.environ.update(self._env(home))
                cfg = load_config()
                cfg["user"] = "Vasya"
                cfg["axes"]["warmth"] = 90
                save_config(cfg)

                # Dry run leaves file untouched
                dry = inject_all(cfg, target="codex", dry_run=True, show_diff=True, version=VERSION)
                self.assertEqual(len(dry["dry_run"]), 1)
                self.assertIn("+", dry["dry_run"][0]["diff"])
                self.assertEqual(agents_md.read_text(encoding="utf-8"), original)

                # Real inject writes block
                rep = inject_all(cfg, target="codex", version=VERSION)
                self.assertEqual(len(rep["updated"]), 1)
                after = agents_md.read_text(encoding="utf-8")
                self.assertIn("Keep this untouched.", after)
                self.assertIn("Vasya's", after)

                # External manual edit inside managed block triggers conflict
                tampered = after.replace("Vasya's", "MANUAL_EDIT's")
                agents_md.write_text(tampered, encoding="utf-8")
                conf = inject_all(cfg, target="codex", version=VERSION)
                self.assertEqual(len(conf["conflict"]), 1)
                self.assertIn("MANUAL_EDIT's", agents_md.read_text(encoding="utf-8"))

                # Force overwrites conflict
                forced = inject_all(cfg, target="codex", force=True, version=VERSION)
                self.assertEqual(len(forced["updated"]), 1)
                self.assertIn("Vasya's", agents_md.read_text(encoding="utf-8"))

                # Rollback restores exact pre-force state
                rb = rollback_last()
                self.assertEqual(len(rb["restored"]), 1)
                self.assertIn("MANUAL_EDIT's", agents_md.read_text(encoding="utf-8"))
            finally:
                os.environ.clear()
                os.environ.update(old_env)

    def test_symlink_escape_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            home = root / "home"
            (home / ".codex").mkdir(parents=True)
            outside = root / "outside.md"
            outside.write_text("DO_NOT_TOUCH", encoding="utf-8")
            (home / ".codex" / "AGENTS.md").symlink_to(outside)

            old_env = os.environ.copy()
            try:
                os.environ.update(self._env(home))
                rep = inject_all(load_config(), target="codex", version=VERSION)
                self.assertEqual(len(rep["fail"]), 1)
                self.assertIn("outside HOME", rep["fail"][0]["detail"])
                self.assertEqual(outside.read_text(encoding="utf-8"), "DO_NOT_TOUCH")
            finally:
                os.environ.clear()
                os.environ.update(old_env)

    def test_cli_exit_codes_and_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            home = Path(td) / "home"
            home.mkdir()
            env = self._env(home)
            run = lambda *a: subprocess.run([sys.executable, "-m", "zxc_voice.cli", *a], env=env, capture_output=True, text=True)

            self.assertEqual(run("version").stdout.strip(), f"zxc.V0ice {VERSION}")
            self.assertEqual(run("axis", "irony", "85").returncode, 0)
            cfg = json.loads(run("json").stdout)
            self.assertEqual(cfg["axes"]["irony"], 85)
            self.assertEqual(cfg["preset"], "custom")

            for bad in [("axis", "irony", "150"), ("set", "nope"), ("prompt", "nope"), ("clip", ""), ("inject", "nope"), ("ui-lang", "de")]:
                self.assertEqual(run(*bad).returncode, 1, f"expected fail for {bad}")


if __name__ == "__main__":
    unittest.main()
