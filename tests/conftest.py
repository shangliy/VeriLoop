"""Run the suite under a throwaway home directory so installer tests stay contained."""
import atexit
import os
import shutil
import tempfile

_home = tempfile.mkdtemp(prefix="veriloop-test-home-")
os.environ["HOME"] = os.environ["USERPROFILE"] = _home
atexit.register(shutil.rmtree, _home, ignore_errors=True)
