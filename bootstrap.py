"""Install project dependencies and build the dashboard using the local venv."""

import os
from pathlib import Path
import shutil
import subprocess
import sys


def install(directory, manifest, command):
    marker = Path(directory) / (
        ".installed" if directory == "node_modules" else "installed"
    )
    if not marker.exists() or Path(manifest).stat().st_mtime > marker.stat().st_mtime:
        subprocess.run(command, check=True)
        marker.touch()


npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
if not npm:
    raise SystemExit("Install Node.js 24 with npm and reopen the terminal.")
Path(".local/omni").mkdir(parents=True, exist_ok=True)
install(
    ".venv",
    "backend/requirements.txt",
    [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--disable-pip-version-check",
        "-r",
        "backend/requirements.txt",
    ],
)
install("node_modules", "package-lock.json", [npm, "ci", "--no-audit", "--no-fund"])
install(
    "frontend/node_modules",
    "frontend/package-lock.json",
    [npm, "--prefix", "frontend", "ci", "--include=dev", "--no-audit", "--no-fund"],
)
subprocess.run([npm, "--prefix", "frontend", "run", "build"], check=True)
