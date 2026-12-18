import os
from pathlib import Path
import secrets
import signal
import socket
import subprocess
import time

import httpx
import uvicorn


def credential(name):
    path = Path(".local") / name
    if not path.exists():
        with path.open("x") as f:
            f.write(secrets.token_hex(32) + "\n")
    value = path.read_text().strip()
    if not value:
        raise RuntimeError(f"Empty credential file: {path}")
    return value


def setup_router(client):
    path = Path(".local/router-key")
    key = os.getenv("OMNIROUTE_API_KEY")
    if not key and not path.exists():
        login = client.post(
            "/api/auth/login", json={"password": env["INITIAL_PASSWORD"]}
        )
        login.raise_for_status()
        response = client.post(
            "/api/keys", json={"name": "Company Gateway", "noLog": True}
        )
        response.raise_for_status()
        with path.open("x") as f:
            f.write(response.json()["key"])
    key = key or path.read_text().strip()
    client.get(
        "/v1/models", headers={"Authorization": "Bearer " + key}
    ).raise_for_status()


for port in (20128, 8000):
    with socket.socket() as sock:
        if sock.connect_ex(("127.0.0.1", port)) == 0:
            raise SystemExit(f"Port {port} is already in use")

if os.name == "nt" and not os.getenv("DATABASE_URL"):
    from backend.database import prepare_database
    import psycopg

    try:
        os.environ["DATABASE_URL"] = prepare_database()
    except psycopg.Error as exc:
        raise SystemExit(
            f"PostgreSQL setup failed. Check the service and .local/postgres.env. {exc}"
        ) from None

credential("admin")
env = dict(
    os.environ,
    DATA_DIR=str(Path(".local/omni").resolve()),
    HOME=str(Path(".local").resolve()),
    OMNIROUTE_SERVER_HOST="127.0.0.1",
    INITIAL_PASSWORD=credential("router-password"),
    REQUIRE_API_KEY="true",
    JWT_SECRET=credential("jwt"),
    API_KEY_SECRET=credential("api-secret"),
    STORAGE_ENCRYPTION_KEY=credential("storage"),
)
for name in (
    "DATABASE_URL",
    "POSTGRES_PASSWORD",
    "PGPASSWORD",
    "OMNIROUTE_API_KEY",
    "OPENAI_API_KEY",
):
    env.pop(name, None)

with open(".local/router.log", "w") as log:
    process = subprocess.Popen(
        [
            "node",
            "node_modules/omniroute/bin/omniroute.mjs",
            "serve",
            "--no-open",
            "--no-tray",
            "--port",
            "20128",
        ],
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=os.name != "nt",
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
    )
    try:
        with httpx.Client(
            base_url="http://127.0.0.1:20128", trust_env=False, timeout=10
        ) as client:
            for _ in range(90):
                if process.poll() is not None:
                    raise RuntimeError("OmniRoute exited. Check .local/router.log")
                try:
                    if client.get("/").status_code < 400:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(1)
            else:
                raise RuntimeError("OmniRoute unavailable. Check .local/router.log")
            setup_router(client)
        print("OmniRoute on port 20128. Gateway token in .local/admin", flush=True)
        uvicorn.run("backend.main:app", host="127.0.0.1", port=8000)
    finally:
        if process.poll() is None:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill.exe", "/PID", str(process.pid), "/T", "/F"], check=False
                )
            else:
                os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=15)
