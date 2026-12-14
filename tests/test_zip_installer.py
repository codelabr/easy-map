"""The zip installer: what it writes into SKILL.md, and the bytes of its scripts.

The zip is how people install when ``irm ... | iex`` is blocked. Every check here
is something that went wrong once, or that fails on a machine nobody tested on:

* a ``uv run`` line left in SKILL.md is a command the user's machine cannot run;
* a byte-order mark in front of SKILL.md's ``---`` hides the skill from Codex;
* Windows PowerShell 5.1 reads a ``.ps1`` without a BOM as ANSI, so every
  Vietnamese message and half the syntax turns to mojibake;
* ``cmd.exe`` reads a ``.bat`` in the OEM code page, so it must be plain ASCII;
* bash dies on CRLF with ``bad interpreter: /bin/bash^M``;
* ``tar.exe``, the libarchive build shipped with Windows 11, silently skips zip
  members whose names carry Vietnamese letters -- the boundary files, measured.
"""

from __future__ import annotations

import importlib.util
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ZIPDIR = ROOT / "install" / "zip"
SKILL = ROOT / "skills" / "easy-map" / "SKILL.md"


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


prepare = load("chuan_bi_skill", ZIPDIR / "chuan_bi_skill.py")
builder = load("build_zip_package", ROOT / "tools" / "build_zip_package.py")

PY = "C:/Users/ABC~1/EASY-M~1/venv/Scripts/python.exe"
ENGINE = "C:/Users/abc/.codex/skills/easy-map/scripts/easy_map.py"


class TestTheRewriteOfTheRealSkillFile(unittest.TestCase):
    """Run on the SKILL.md that ships, not on a fixture that agrees with itself."""

    @classmethod
    def setUpClass(cls):
        cls.original = SKILL.read_text(encoding="utf-8")
        cls.text, cls.stats = prepare.rewrite(cls.original, PY, ENGINE, windows=True)

    def test_no_uv_is_left_anywhere(self):
        left = [ln for ln in self.text.splitlines()
                if re.search(r"(?<![\w-])uv(?![\w-])", ln)]
        self.assertEqual(left, [])

    def test_every_uv_command_became_the_environment_interpreter(self):
        wanted = self.original.count(prepare.UV_FULL) + self.original.count(prepare.UV_SHORT)
        self.assertGreater(wanted, 0, "SKILL.md no longer runs anything through uv")
        self.assertEqual(self.text.count(PY + " "), wanted)

    def test_every_engine_path_points_at_the_installed_copy(self):
        # The installed path itself ends in skills/easy-map/scripts/easy_map.py,
        # so take the absolute ones out before looking for a relative one left.
        self.assertEqual(self.text.count(f'"{ENGINE}"'), self.stats["engine_paths"])
        self.assertNotIn(prepare.ENGINE, self.text.replace(f'"{ENGINE}"', ""))

    def test_the_frontmatter_is_first(self):
        self.assertTrue(self.text.startswith("---"))
        self.assertTrue(self.text.encode("utf-8")[:3] == b"---")

    def test_only_the_uv_notes_were_removed(self):
        """Cutting a block by markers could take new content with it. Every line
        outside that block, and outside the lines rewritten on purpose, must
        survive unchanged."""
        start = self.original.index(prepare.UV_NOTES_START)
        end = self.original.index(prepare.UV_NOTES_END, start)
        outside = self.original[:start] + self.original[end:]
        untouched = [ln for ln in outside.splitlines()
                     if ln.strip() and prepare.ENGINE not in ln
                     and prepare.DEPS_OLD not in ln]
        missing = [ln for ln in untouched if ln not in self.text]
        self.assertEqual(missing, [])

    def test_the_powershell_note_only_on_windows(self):
        mac, _ = prepare.rewrite(self.original, "/Users/a/.easy-map/venv/bin/python",
                                 ENGINE, windows=False)
        self.assertIn("call operator", self.text)
        self.assertNotIn("call operator", mac)

    def test_a_changed_skill_file_stops_the_install(self):
        """Better to fail the install than to ship a SKILL.md half rewritten."""
        broken = self.original.replace(prepare.UV_NOTES_START, "Something else entirely")
        with self.assertRaises(SystemExit):
            prepare.rewrite(broken, PY, ENGINE, windows=True)
        extra = self.original.replace(prepare.UV_FULL, "uv run --with polars python ", 1)
        with self.assertRaises(SystemExit):
            prepare.rewrite(extra, PY, ENGINE, windows=True)


class TestTheBytesOfTheScripts(unittest.TestCase):
    def test_the_powershell_installer_carries_a_bom(self):
        self.assertEqual((ZIPDIR / "cai-dat-windows.ps1").read_bytes()[:3], b"\xef\xbb\xbf")

    def test_the_batch_file_is_ascii(self):
        self.assertTrue((ZIPDIR / "CAI-DAT-WINDOWS.bat").read_bytes().isascii())

    def test_the_package_normalises_line_endings(self):
        """Git on Windows may hand the build CRLF; the zip must not carry it."""
        for name in ("cai-dat-macos.sh", "CAI-DAT-MACOS.command"):
            data = builder.normalise(name, (ZIPDIR / name).read_bytes().replace(b"\n", b"\r\n"))
            self.assertNotIn(b"\r\n", data, name)
        data = builder.normalise("CAI-DAT-WINDOWS.bat", b"a\nb\r\nc\n")
        self.assertEqual(data, b"a\r\nb\r\nc\r\n")

    def test_the_mac_scripts_start_with_bash(self):
        for name in ("cai-dat-macos.sh", "CAI-DAT-MACOS.command"):
            self.assertTrue((ZIPDIR / name).read_bytes().startswith(b"#!/bin/bash"), name)

    def test_the_final_check_cannot_pass_on_empty_output(self):
        """Step 7 once printed CÀI ĐẶT HOÀN TẤT after checking nothing: the check
        command came back empty, ConvertFrom-Json turned that into $null without
        an error, the loop ran zero times, and only a JSON parse error was being
        caught. Success must require a country with units actually read back."""
        ps1 = (ZIPDIR / "cai-dat-windows.ps1").read_text(encoding="utf-8-sig")
        step7 = ps1[ps1.index("Step 7"):ps1.index("CÀI ĐẶT HOÀN TẤT")]
        self.assertIn("unit_count -gt 0", step7)
        guard = step7[step7.index("if (-not $found) {"):]
        guard = guard[:guard.index("\n}")]           # the block, to its closing brace
        self.assertIn("Stop-With", guard)
        sh = (ZIPDIR / "cai-dat-macos.sh").read_text(encoding="utf-8")
        step7 = sh[sh.index('step 7'):sh.index("CÀI ĐẶT HOÀN TẤT")]
        self.assertIn('[ -n "$summary" ] || stop_with', step7)

    def test_the_launchers_run_the_scripts_that_exist(self):
        bat = (ZIPDIR / "CAI-DAT-WINDOWS.bat").read_text(encoding="ascii")
        self.assertIn(r"cai-dat\cai-dat-windows.ps1", bat)
        self.assertIn("-ExecutionPolicy Bypass", bat)
        command = (ZIPDIR / "CAI-DAT-MACOS.command").read_text(encoding="utf-8")
        self.assertIn("cai-dat/cai-dat-macos.sh", command)


class TestThePackageLayout(unittest.TestCase):
    def test_boundary_names_become_ascii(self):
        got = builder.ascii_layer_name("viet-nam/province/Việt Nam (tỉnh thành) - 34.SHP")
        self.assertEqual(got, "viet-nam/province/viet-nam-province.shp")
        self.assertTrue(got.isascii())

    def test_every_component_of_a_layer_keeps_one_stem(self):
        stems = {Path(builder.ascii_layer_name(f"viet-nam/commune/Việt Nam (phường xã) - 34{s}")).stem
                 for s in (".shp", ".dbf", ".shx", ".prj", ".cpg")}
        self.assertEqual(stems, {"viet-nam-commune"})

    def test_a_non_ascii_member_cannot_enter_the_zip(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            pkg = builder.Package(Path(tmp) / "t.zip")
            try:
                with self.assertRaises(SystemExit):
                    pkg.add_bytes("shapefiles/Việt Nam.shp", b"x")
            finally:
                pkg.close()

    def test_the_installers_are_the_ones_the_scripts_look_for(self):
        """The .ps1 globs python-3.13*-amd64.exe, the .sh python-3.13*-macos*.pkg."""
        names = list(builder.PYTHON)
        self.assertTrue(any(re.fullmatch(r"python-3\.13[\d.]*-amd64\.exe", n) for n in names))
        self.assertTrue(any(re.fullmatch(r"python-3\.13[\d.]*-macos\d*\.pkg", n) for n in names))
        for digest in (d for _, d in builder.PYTHON.values()):
            self.assertRegex(digest, r"^[0-9a-f]{64}$")


class TestTheRequirements(unittest.TestCase):
    def pins(self) -> dict[str, str]:
        out = {}
        for line in (ZIPDIR / "requirements.txt").read_text(encoding="utf-8").splitlines():
            line = line.split("#")[0].strip()
            if line:
                name, _, version = line.partition("==")
                out[name.lower()] = version
        return out

    def test_every_library_the_engine_imports_is_pinned(self):
        """Read the imports off the engine, so a new one cannot be forgotten."""
        imported = set()
        for path in (ROOT / "skills" / "easy-map" / "scripts").rglob("*.py"):
            for m in re.finditer(r"^\s*(?:import|from)\s+([a-zA-Z_]\w*)",
                                 path.read_text(encoding="utf-8"), re.MULTILINE):
                imported.add(m.group(1))
        third_party = imported & {"pandas", "numpy", "openpyxl", "geopandas", "shapely",
                                  "pyogrio", "matplotlib", "mapclassify", "rapidfuzz"}
        self.assertTrue(third_party)
        self.assertEqual(sorted(third_party - set(self.pins())), [])

    def test_xls_can_be_read(self):
        """The engine accepts .xls; pandas cannot open one without xlrd."""
        self.assertIn("xlrd", self.pins())

    def test_every_pin_is_exact(self):
        self.assertTrue(all(re.fullmatch(r"\d+(\.\d+)+", v) for v in self.pins().values()),
                        self.pins())


if __name__ == "__main__":
    unittest.main()
