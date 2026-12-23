"""Runs the test suite. Every test uses its own temporary data folder; game files are only read.

    python tests/run.py --roms FOLDER [--program PATH] [names …]

--program: run the tests inside a frozen build made with --keep-devtest or --only-program (path of devtest.exe).
"""
import argparse
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = ["i18n", "timing", "controllers", "cores", "controller_app", "app", "dialogs"]
NO_GAMES = {"i18n", "timing", "controllers", "dialogs"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--roms", default=os.environ.get("TEST_ROMS", ""), help="folder with your own game files")
    ap.add_argument("--program", help="devtest.exe of a frozen build")
    ap.add_argument("names", nargs="*", default=[])
    a = ap.parse_args()
    env = {**os.environ, "TEST_ROMS": a.roms, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1",
           "TEST_STDLIB": os.path.dirname(os.__file__)}
    if a.program:
        exes = [f for f in os.listdir(os.path.dirname(os.path.abspath(a.program))) if f.endswith(".exe")]
        main_exe = next(f for f in exes if f != "devtest.exe")
        env["TEST_PROGRAM"] = os.path.join(os.path.dirname(os.path.abspath(a.program)), main_exe)
        TESTS.append("program")
    failed = []
    for name in a.names or TESTS:
        if name not in NO_GAMES and not a.roms:
            print(f"{name}: skipped, needs --roms")
            continue
        t0 = time.time()
        cmd = [os.path.abspath(a.program) if a.program else sys.executable, os.path.join(HERE, f"test_{name}.py")]
        r = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        ok = r.returncode == 0
        print(f"{name}: {'OK' if ok else 'FAILED'} ({time.time() - t0:.0f} s)", flush=True)
        if not ok:
            failed.append(name)
            print("   " + "\n   ".join((r.stdout + r.stderr).splitlines()[-25:]))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
