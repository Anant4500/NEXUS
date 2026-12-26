"""Start NEXUS on this computer for building and testing.

Double-click start.bat, or run:  python scripts/start.py

Starts the backend and the web app, opens the browser, and stops both when
this window is closed or Ctrl+C is pressed. This is for local use only; the
live site is started differently (see docs/SETUP.md).
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND = os.path.join(ROOT, "backend")
DEMO_LOGINS = os.path.join(BACKEND, "local_data", "demo-logins.txt")
API_READY = "http://127.0.0.1:8001/api/v1/readyz"
APP = "http://localhost:5173"
NEEDED = ("fastapi", "uvicorn", "sqlalchemy", "alembic", "bcrypt", "networkx",
          "pydantic_settings", "multipart", "email_validator", "pypdf", "openpyxl",
          "pymupdf", "PIL", "pytesseract")


def say(text: str) -> None:
    print(f"  {text}", flush=True)


def stop(text: str) -> None:
    say(text)
    sys.exit(1)


def answers(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=2) as reply:
            return reply.status == 200
    except OSError:
        return False


def wait_for(url: str, process: subprocess.Popen, what: str, seconds: int = 90) -> None:
    deadline = time.time() + seconds
    while time.time() < deadline:
        if answers(url):
            return
        if process.poll() is not None:
            raise RuntimeError(f"{what} stopped while starting. The reason is shown above.")
        time.sleep(0.4)
    raise RuntimeError(f"{what} did not start within {seconds} seconds.")


def prepare() -> str:
    """Install whatever is missing. Returns the path of node."""
    if sys.version_info < (3, 10):
        stop("NEXUS needs Python 3.10 or newer: https://www.python.org/downloads/")
    node = shutil.which("node")
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not node or not npm:
        stop("Node.js is not installed. Get it from https://nodejs.org/ and start again.")

    from importlib.util import find_spec
    if any(find_spec(name) is None for name in NEEDED):
        say("Installing the Python packages (first start only) ...")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r",
                        os.path.join(BACKEND, "requirements.txt")], check=True)
    if not os.path.isdir(os.path.join(ROOT, "node_modules", "vite")):
        say("Installing the web packages (first start only) ...")
        subprocess.run([npm, "install", "--no-fund", "--no-audit"], cwd=ROOT, check=True)
    if not os.path.isfile(os.path.join(ROOT, "data", "raw", "firs.json")):
        say("Creating the sample data ...")
        subprocess.run([sys.executable, os.path.join(ROOT, "data", "generator.py")], check=True)
    return node


def main() -> int:
    parser = argparse.ArgumentParser(description="Start NEXUS on this computer")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    open_browser = not parser.parse_args().no_browser

    print("\n  NEXUS\n")
    if answers(API_READY) and answers(APP):
        say(f"NEXUS is already running: {APP}")
        if open_browser:
            webbrowser.open(APP)
        return 0

    node = prepare()
    running: list[subprocess.Popen] = []
    try:
        say("Starting the backend ...")
        # The web app expects the backend on 8001, whatever PORT is set to here.
        running.append(subprocess.Popen([sys.executable, "run.py"], cwd=BACKEND,
                                        env={**os.environ, "PORT": "8001"}))
        wait_for(API_READY, running[0], "The backend")

        if not os.path.isfile(DEMO_LOGINS):
            subprocess.run([sys.executable, "-m", "app.manage", "demo-users"], cwd=BACKEND)

        say("Starting the web app ...")
        running.append(subprocess.Popen(
            [node, os.path.join(ROOT, "node_modules", "vite", "bin", "vite.js")], cwd=ROOT))
        wait_for(APP, running[1], "The web app")

        print()
        say(f"NEXUS is ready:  {APP}")
        if os.path.isfile(DEMO_LOGINS):
            say(f"Demo logins:     {DEMO_LOGINS}")
        say("Keep this window open while you use it. Press Ctrl+C to stop.\n")
        if open_browser:
            webbrowser.open(APP)
        while all(p.poll() is None for p in running):
            time.sleep(1)
        say("One part of NEXUS stopped, so the rest is stopping too.")
        return 1
    except KeyboardInterrupt:
        say("Stopping NEXUS.")
        return 0
    except (RuntimeError, subprocess.CalledProcessError) as exc:
        say(str(exc))
        return 1
    finally:
        for process in running:
            if process.poll() is None:
                process.terminate()
        for process in running:
            try:
                process.wait(10)
            except subprocess.TimeoutExpired:
                process.kill()


if __name__ == "__main__":
    sys.exit(main())
