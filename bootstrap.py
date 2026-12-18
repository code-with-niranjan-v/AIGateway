"""Install project dependencies and build the dashboard using the local venv."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys


def install(directory, manifest, command):
    marker = Path(directory) / (".installed" if directory == "node_modules" else "installed")
    if not marker.exists() or Path(manifest).stat().st_mtime > marker.stat().st_mtime:
        subprocess.run(command, check=True)
        marker.touch()


npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
if not npm:
    raise SystemExit("Install Node.js 24 with npm and reopen the terminal.")
Path(".local/omni").mkdir(parents=True, exist_ok=True)
Path("dist").mkdir(exist_ok=True)
install(".venv", "requirements.txt", [
    sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-r", "requirements.txt"
])
install("node_modules", "package-lock.json", [npm, "ci", "--no-audit", "--no-fund"])
esbuild = Path("node_modules/.bin") / ("esbuild.cmd" if os.name == "nt" else "esbuild")
subprocess.run([str(esbuild), "web/app.jsx", "--bundle", "--minify", "--outdir=dist"], check=True)
html = Path("web/index.html").read_text(encoding="utf-8")
for asset in ("app.js", "app.css"):
    version = hashlib.sha256((Path("dist") / asset).read_bytes()).hexdigest()[:12]
    html = html.replace("/" + asset, f"/{asset}?v={version}")
Path("dist/index.html").write_text(html, encoding="utf-8")
