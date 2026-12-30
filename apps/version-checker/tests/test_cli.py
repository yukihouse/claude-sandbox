import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from version_checker.cli import main

from .pe_fixtures import build_pe, build_version_resource_section


class TestMain(unittest.TestCase):
    def setUp(self):
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp_dir.cleanup)
        self.tmp_path = Path(self._tmp_dir.name)

    def write_exe(self, data: bytes) -> Path:
        path = self.tmp_path / "sample.exe"
        path.write_bytes(data)
        return path

    def run_cli(self, path: Path) -> tuple[int, str, str]:
        """Run the CLI on `path`; return (exit code, stdout, stderr)."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            exit_code = main([str(path)])
        return exit_code, out.getvalue().strip(), err.getvalue().strip()

    def test_cli_prints_ok_and_exits_zero_when_version_info_present(self):
        exe_path = self.write_exe(build_pe(build_version_resource_section()))
        self.assertEqual(self.run_cli(exe_path), (0, "ok", ""))

    def test_cli_prints_ng_and_exits_one_when_version_info_missing(self):
        exe_path = self.write_exe(build_pe(resource_section=None))
        self.assertEqual(self.run_cli(exe_path), (1, "ng", ""))

    def test_cli_exits_two_on_missing_file(self):
        exit_code, _, err = self.run_cli(self.tmp_path / "does_not_exist.exe")
        self.assertEqual(exit_code, 2)
        self.assertIn("error", err)

    def test_cli_exits_two_on_invalid_pe_file(self):
        exit_code, _, err = self.run_cli(self.write_exe(b"this is not a PE file"))
        self.assertEqual(exit_code, 2)
        self.assertIn("not a valid PE file", err)

    def test_cli_requires_an_argument(self):
        with self.assertRaises(SystemExit):
            main([])


if __name__ == "__main__":
    unittest.main()
