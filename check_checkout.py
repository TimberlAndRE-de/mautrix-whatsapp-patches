"""Exercise the documented preparation command on a clean local clone of HEAD."""
from pathlib import Path
import subprocess
import sys

checkout = Path(sys.argv[1]).resolve()
if checkout.exists():
    sys.exit("Choose a new checkout directory")
subprocess.run(["git", "clone", "--no-local", "--quiet", str(Path(__file__).resolve().parent),
                str(checkout)], check=True)
if (checkout / "work").exists():
    sys.exit("Expected no work directory in a clean clone")
cmd = [sys.executable, "prepare.py", "work/run"]
subprocess.run(cmd, cwd=checkout, check=True)
retry = subprocess.run(cmd, cwd=checkout, capture_output=True, text=True)
if retry.returncode == 0 or "FileExistsError" not in retry.stderr:
    sys.exit("Expected existing destination refusal")
(checkout / "patches/mx.patch").rename(checkout / "mx.patch")
try:
    missing = subprocess.run([*cmd[:-1], "work/missing"], cwd=checkout,
                             capture_output=True, text=True)
    if missing.returncode == 0 or "missing patch" not in missing.stderr:
        sys.exit("Missing framework patch was not rejected")
finally:
    (checkout / "mx.patch").rename(checkout / "patches/mx.patch")
print("Clean preparation and negative checks passed")
