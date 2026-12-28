import io
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import candidate


class BuildTests(unittest.TestCase):
    def test_bad_patch_before_fetch(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "patches").mkdir()
            for item in ("prepare.py", "upstream.lock.json", "patches/wa.patch", "patches/mx.patch"):
                (root / item).write_bytes((candidate.ROOT / item).read_bytes())
            with (root / "patches/wa.patch").open("ab") as f:
                f.write(b"drift")
            result = subprocess.run([sys.executable, root / "prepare.py", root / "work/run"],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Patch checksum mismatch", result.stderr)
            self.assertFalse((root / "work/run/mx").exists())

    def test_missing_source_and_licenses(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "source.tar.gz"
            with tarfile.open(path, "w:gz"):
                pass
            with self.assertRaises(KeyError):
                candidate.check_source(path)
            with tarfile.open(path, "w:gz") as src:
                for name in candidate.RECIPE:
                    data = (candidate.ROOT / name).read_bytes().replace(b"\r\n", b"\n")
                    item = tarfile.TarInfo("recipe/" + name)
                    item.size = len(data)
                    src.addfile(item, io.BytesIO(data))
            with self.assertRaisesRegex(KeyError, "wa/LICENSE"):
                candidate.check_source(path)

    @patch("candidate.output", return_value="")
    @patch("candidate.run", side_effect=subprocess.CalledProcessError(1, "unittest"))
    def test_failed_tests_stop_build(self, execute, _):
        with self.assertRaises(subprocess.CalledProcessError):
            candidate.build(Path("unused"))
        execute.assert_called_once_with(sys.executable, "-m", "unittest", "-v")
