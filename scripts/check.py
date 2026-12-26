"""Checks the whole of NEXUS. Takes two or three minutes.

Double-click check.bat, or run:  python scripts/check.py

    1  the web app is built, and every page is drawn once
    2  all automated tests of the backend, several files at a time
    3  a whole case on a freshly installed NEXUS (scripts/live_check.py)

Everything works on temporary data. Your cases are not touched, and NEXUS may
keep running meanwhile. Options:

    --one-by-one   run the tests one file after the other, on a slow computer
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND = os.path.join(ROOT, "backend")
LIMIT = 300  # seconds for one test file


def run(command: list[str], folder: str = ROOT, seconds: int = LIMIT) -> tuple[bool, str]:
    try:
        done = subprocess.run(command, cwd=folder, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=seconds, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    except subprocess.TimeoutExpired as exc:
        said = exc.stdout or b""
        return False, (said.decode("utf-8", "replace") if isinstance(said, bytes) else said) + "\nTook too long, stopped."
    return done.returncode == 0, done.stdout + done.stderr


def say(good: bool, what: str) -> None:
    print(f"  {'ok  ' if good else 'FAIL'}  {what}", flush=True)


def web_app() -> list[str]:
    node = shutil.which("node")
    if not node or not os.path.isdir(os.path.join(ROOT, "node_modules")):
        say(False, "Node.js or the web packages are missing. Start NEXUS once with start.bat.")
        return ["web app"]
    bad = []
    good, said = run([node, os.path.join("node_modules", "vite", "bin", "vite.js"), "build"])
    say(good, "the web app is built")
    if not good:
        print(said[-3000:])
        bad.append("building the web app")
    good, said = run([node, os.path.join("scripts", "frontend-sanity.mjs")])
    say(good, f"{len(re.findall(r'^ +ok ', said, re.M))} pages and panels are drawn")
    if not good:
        print("\n".join(x for x in said.splitlines() if not re.match(r"\s+ok ", x))[-3000:])
        bad.append("drawing the pages")
    return bad


def tests(at_once: int) -> list[str]:
    if any(find_spec(name) is None for name in ("pytest", "moto")):
        say(False, "The tests need two more packages: python -m pip install -r backend/requirements-dev.txt")
        return ["tests of the backend"]
    folder = os.path.join(BACKEND, "tests")
    names = sorted((n for n in os.listdir(folder) if re.fullmatch(r"test_\w+\.py", n)),
                   key=lambda n: -os.path.getsize(os.path.join(folder, n)))
    count, bad = {"passed": 0, "failed": 0, "error": 0, "skipped": 0}, []

    def one(name: str):
        good, said = run([sys.executable, "-m", "pytest", os.path.join("tests", name), "-q", "-rfEs", "--tb=short",
                          "-p", "no:cacheprovider", "-W", "ignore"], BACKEND)
        return name, good, said

    with ThreadPoolExecutor(at_once) as pool:
        for name, good, said in pool.map(one, names):
            last = said.strip().splitlines()[-1] if said.strip() else ""
            for number, what in re.findall(r"(\d+) (passed|failed|error|skipped)", last):
                count[what] += int(number)
            for x in re.findall(r"^SKIPPED .*", said, re.M):
                print("        skipped:", x[8:])
            if not good:
                bad.append(name)
                say(False, name)
                print(said[-4000:])
    say(not bad, f"{count['passed']} tests in {len(names)} files passed"
        + (f", {count['failed'] + count['error']} failed" if bad else "")
        + (f", {count['skipped']} skipped" if count["skipped"] else ""))
    return bad


def live() -> list[str]:
    good, said = run([sys.executable, os.path.join("scripts", "live_check.py")])
    done = re.search(r"(\d+) checks passed, (\d+) failed", said)
    say(good, f"a whole case, worked by several people at once: {done.group(0) if done else 'stopped'}")
    if not good:
        print(said[-5000:])
    return [] if good else ["live check"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the whole of NEXUS")
    parser.add_argument("--one-by-one", action="store_true", help="for a slow computer")
    at_once = 1 if parser.parse_args().one_by_one else max(1, min(5, (os.cpu_count() or 2) - 1))

    began = time.time()
    # Whatever a test leaves behind goes here, and is removed at the end.
    scratch = tempfile.mkdtemp(prefix="nexus-check-")
    os.environ["TMP"] = os.environ["TEMP"] = os.environ["TMPDIR"] = scratch
    print("\nChecking NEXUS. This takes two or three minutes ...\n", flush=True)
    if not os.path.isfile(os.path.join(ROOT, "data", "raw", "firs.json")):
        # A fresh copy that was never started has no sample data yet.
        subprocess.run([sys.executable, os.path.join(ROOT, "data", "generator.py")], check=True, capture_output=True)
    try:
        if at_once == 1:
            bad = web_app() + tests(1) + live()
        else:  # the last part needs the web app, the tests need neither
            with ThreadPoolExecutor(1) as aside:
                tested = aside.submit(tests, at_once)
                bad = web_app() + live()
                bad += tested.result()
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    print(f"\n{'Everything works.' if not bad else 'Not in order: ' + ', '.join(bad)}"
          f"  ({time.time() - began:.0f} seconds)\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
