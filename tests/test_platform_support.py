"""Unit tests for the cross-platform (Windows / macOS / Linux) support helpers.

Run with:  python -m unittest discover -s tests -v
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import esp_workflow as wf  # noqa: E402


class WindowsHelpersTest(unittest.TestCase):
    def test_executable_names_windows(self) -> None:
        with mock.patch.object(wf, "IS_WINDOWS", True):
            self.assertEqual(wf.executable_names("multiwfn")[0], "Multiwfn.exe")
            self.assertEqual(wf.executable_names("vmd")[0], "vmd.exe")
            self.assertEqual(wf.executable_names("tachyon")[0], "tachyon_WIN32.exe")

    def test_executable_names_posix(self) -> None:
        with mock.patch.object(wf, "IS_WINDOWS", False), mock.patch.object(wf, "IS_MACOS", False):
            self.assertEqual(wf.executable_names("multiwfn")[0], "Multiwfn")
            self.assertEqual(wf.executable_names("vmd")[0], "vmd")
            self.assertEqual(wf.executable_names("tachyon")[0], "tachyon_LINUXAMD64")

    def test_resolve_explicit_exe_without_exec_bit(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "Multiwfn.exe"
            exe.write_text("stub")
            with mock.patch.object(wf, "IS_WINDOWS", True):
                self.assertEqual(wf.resolve_executable(str(exe), "multiwfn"), str(exe.resolve()))

    def test_resolve_install_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "Multiwfn.exe").write_text("stub")
            with mock.patch.object(wf, "IS_WINDOWS", True):
                self.assertEqual(wf.resolve_executable(str(folder), "multiwfn"),
                                 str((folder / "Multiwfn.exe").resolve()))

    def test_wrap_batch_command(self) -> None:
        with mock.patch.object(wf, "IS_WINDOWS", True):
            self.assertEqual(wf.wrap_batch_command(["run.bat", "arg"]),
                             ["cmd", "/c", "run.bat", "arg"])
            self.assertEqual(wf.wrap_batch_command(["Multiwfn.exe", "1.fchk"]),
                             ["Multiwfn.exe", "1.fchk"])
        with mock.patch.object(wf, "IS_WINDOWS", False):
            self.assertEqual(wf.wrap_batch_command(["run.bat"]), ["run.bat"])

    def test_bat_content_matches_drawesp_pattern(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bat = Path(tmp) / "ESPiso_auto.bat"
            wf.write_multiwfn_bat(
                bat, r"C:\Program Files\Multiwfn\Multiwfn.exe", "1.fchk",
                "ESPiso_auto.txt", ["-ESPrhoiso", "0.001"])
            text = bat.read_bytes().decode("utf-8")
            self.assertIn('cd /d "%~dp0"', text)
            self.assertIn(r'"C:\Program Files\Multiwfn\Multiwfn.exe" "1.fchk" -ESPrhoiso 0.001', text)
            self.assertIn('< "ESPiso_auto.txt"', text)
            self.assertTrue(text.endswith("exit /b 0\r\n"))
            self.assertNotIn("\n", text.replace("\r\n", ""))

    def test_bat_percent_is_escaped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bat = Path(tmp) / "x.bat"
            wf.write_multiwfn_bat(bat, r"C:\100%\Multiwfn.exe", "1.fchk", "deck.txt")
            self.assertIn(r"C:\100%%\Multiwfn.exe", bat.read_text(encoding="utf-8"))

    def test_run_multiwfn_bat_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            with mock.patch.object(wf, "run_command") as run:
                wf.run_multiwfn(work, "C:\\Multiwfn.exe", "1.fchk", "deck.txt",
                                "ESPiso.log", engine="bat", extra_args=["-ESPrhoiso", "0.001"])
            run.assert_called_once_with(["cmd", "/c", "deck.bat"], work, "ESPiso.log")
            self.assertTrue((work / "deck.bat").is_file())

    def test_run_multiwfn_direct_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            with mock.patch.object(wf, "run_command") as run:
                wf.run_multiwfn(work, "Multiwfn", "1.fchk", "deck.txt",
                                "ESPiso.log", engine="direct", extra_args=["-ESPrhoiso", "0.001"])
            run.assert_called_once_with(
                ["Multiwfn", "1.fchk", "-ESPrhoiso", "0.001"], work, "ESPiso.log",
                work / "deck.txt")

    def test_deck_uses_crlf_on_windows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            deck = Path(tmp) / "deck.txt"
            with mock.patch.object(wf, "IS_WINDOWS", True):
                wf.write_deck(deck, ["5", "1", "q"])
            self.assertEqual(deck.read_bytes(), b"5\r\n1\r\nq\r\n")

    def test_tachyon_sibling_lookup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            vmd = root / "bin" / "vmd"
            tachyon = root / "lib" / "vmd" / "tachyon_LINUXAMD64"
            vmd.parent.mkdir(parents=True)
            tachyon.parent.mkdir(parents=True)
            vmd.write_text("stub")
            tachyon.write_text("stub")
            with mock.patch.object(wf, "IS_WINDOWS", False):
                self.assertIn(tachyon, wf._tachyon_siblings(str(vmd)))


class MacOSHelpersTest(unittest.TestCase):
    """macOS reuses the drawESP idea but launches Multiwfn through a POSIX sh script."""

    def test_executable_names_macos(self) -> None:
        with mock.patch.object(wf, "IS_WINDOWS", False), mock.patch.object(wf, "IS_MACOS", True):
            self.assertEqual(wf.executable_names("multiwfn")[0], "Multiwfn")
            self.assertEqual(wf.executable_names("vmd")[0], "vmd")
            self.assertEqual(wf.executable_names("tachyon")[0], "tachyon_MACOSXARM64")

    def test_auto_engine_per_platform(self) -> None:
        cases = ((True, False, "bat"), (False, True, "sh"), (False, False, "direct"))
        for windows, macos, expected in cases:
            with mock.patch.object(wf, "IS_WINDOWS", windows), mock.patch.object(wf, "IS_MACOS", macos):
                self.assertEqual(wf.resolve_engine("auto"), expected)
                self.assertEqual(wf.resolve_engine("direct"), "direct")

    def test_sh_content_matches_drawesp_pattern(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "ESPiso_auto.sh"
            wf.write_multiwfn_sh(script, "/Applications/Multiwfn/Multiwfn", "1.fchk",
                                 "ESPiso_auto.txt", ["-ESPrhoiso", "0.001"])
            text = script.read_text(encoding="utf-8")
            self.assertTrue(text.startswith("#!/bin/sh\n"))
            self.assertIn('cd "$(dirname "$0")" || exit 1', text)
            self.assertIn("'/Applications/Multiwfn/Multiwfn' '1.fchk' '-ESPrhoiso' '0.001'"
                          " < 'ESPiso_auto.txt'", text)
            self.assertTrue(text.endswith("exit 0\n"))
            self.assertNotIn("\r", text)
            self.assertTrue(script.stat().st_mode & 0o111)

    def test_sh_quote_escapes_single_quote(self) -> None:
        self.assertEqual(wf._sh_quote("/tmp/Bob's file/Multiwfn"),
                         "'/tmp/Bob'\\''s file/Multiwfn'")

    def test_run_multiwfn_sh_mode(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            with mock.patch.object(wf, "run_command") as run:
                wf.run_multiwfn(work, "/opt/Multiwfn", "1.fchk", "deck.txt",
                                "ESPiso.log", engine="sh", extra_args=["-ESPrhoiso", "0.001"])
            run.assert_called_once_with(["sh", "deck.sh"], work, "ESPiso.log")
            self.assertTrue((work / "deck.sh").is_file())

    def test_run_multiwfn_auto_on_macos(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            with mock.patch.object(wf, "IS_WINDOWS", False), mock.patch.object(wf, "IS_MACOS", True), \
                    mock.patch.object(wf, "run_command") as run:
                wf.run_multiwfn(work, "/opt/Multiwfn", "1.fchk", "deck.txt", "ESPiso.log")
            run.assert_called_once_with(["sh", "deck.sh"], work, "ESPiso.log")

    def test_tachyon_lookup_inside_macos_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            contents = Path(tmp) / "VMD.app" / "Contents"
            vmd = contents / "MacOS" / "VMD"
            tachyon = contents / "vmd" / "tachyon_MACOSXARM64"
            vmd.parent.mkdir(parents=True)
            tachyon.parent.mkdir(parents=True)
            vmd.write_text("stub")
            tachyon.write_text("stub")
            with mock.patch.object(wf, "IS_WINDOWS", False), mock.patch.object(wf, "IS_MACOS", True), \
                    mock.patch.object(wf.shutil, "which", return_value=None):
                self.assertIn(tachyon, wf._tachyon_siblings(str(vmd)))
                self.assertEqual(wf.resolve_executable(None, "tachyon", search_from=str(vmd)),
                                 str(tachyon.resolve()))

    def test_deck_uses_lf_on_macos(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            deck = Path(tmp) / "deck.txt"
            with mock.patch.object(wf, "IS_WINDOWS", False):
                wf.write_deck(deck, ["5", "1", "q"])
            self.assertEqual(deck.read_bytes(), b"5\n1\nq\n")


if __name__ == "__main__":
    unittest.main()
