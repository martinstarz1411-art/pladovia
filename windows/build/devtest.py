"""Development only: runs a test script inside the frozen program (never part of a release)."""
import os
import runpy
import sys

sys.argv = sys.argv[1:]
sys.path.insert(0, os.path.dirname(os.path.abspath(sys.argv[0])))
if os.environ.get("TEST_STDLIB"):                          # modules needed by tests only, e.g. unittest
    lib = os.environ["TEST_STDLIB"]
    sys.path += [lib, os.path.join(os.path.dirname(lib), "DLLs")]
runpy.run_path(sys.argv[0], run_name="__main__")
