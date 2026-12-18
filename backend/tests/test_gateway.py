"""Run from the project directory after ./start has built the UI."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

runtime = tempfile.TemporaryDirectory(dir=Path.cwd() / ".local")
os.environ["XDG_RUNTIME_DIR"] = runtime.name
import pgserver

test_pg = pgserver.get_server(Path(runtime.name) / "db", cleanup_mode="delete")
os.environ["DATABASE_URL"] = test_pg.get_uri()
os.environ["OMNIROUTE_API_KEY"] = "test-internal"
import psycopg

from backend import main as gateway
from backend.services.auth import admin_token


class AccessTest(unittest.TestCase):
    def test_lifecycle(self):
        client = TestClient(gateway.app)
        admin = {"Authorization": "Bearer " + admin_token}
        self.assertEqual(client.get("/api/state").status_code, 401)

        def create(route, **body):
            response = client.post("/api/" + route, headers=admin, json=body)
            self.assertEqual(response.status_code, 200)
            return response.json()

        team = create("teams", name="Dev")["id"]
        member = create("members", team=team, name="N")["id"]
        model = "gpt-4o-mini"

        def issue(quota):
            key = create("keys", member=member, cents=1, model=model, quota=quota)[
                "key"
            ]
            return {"Authorization": "Bearer " + key}

        headers = issue(100)
        self.assertEqual(
            client.get("/v1/models", headers=headers).json()["data"][0]["id"], model
        )
        self.assertEqual(client.get("/api/state", headers=headers).status_code, 401)

        def chat(**kwargs):
            body = dict(
                model=model, messages=[dict(role="user", content="hi")], max_tokens=60
            )
            return client.post(
                "/v1/chat/completions", headers=headers, json=body | kwargs
            )

        with patch("backend.services.inference.httpx.post") as forward:
            self.assertEqual(chat(model="other").status_code, 403)
            self.assertEqual(chat(stream=True).status_code, 422)
            self.assertEqual(chat(max_tokens=100).status_code, 429)
            forward.assert_not_called()

            def reply(url, **kwargs):
                self.assertEqual(
                    kwargs["headers"]["Authorization"], "Bearer test-internal"
                )
                self.assertEqual(kwargs["json"]["model"], "openai/" + model)
                self.assertEqual(chat().status_code, 429)
                return httpx.Response(
                    200,
                    request=httpx.Request("POST", url),
                    json=dict(
                        choices=[{"index": 0}],
                        usage=dict(prompt_tokens=8, completion_tokens=2),
                    ),
                )

            forward.side_effect = reply
            self.assertEqual(chat().status_code, 200)
            row = client.get("/api/state", headers=admin).json()["keys"][0]
            self.assertEqual((row["used"], row["spent"]), (10, 2400))
            path = f"/api/keys/{row['id']}"
            policy = dict(
                name="Edited", model=model, quota=9, cents=20, paused=False, version=1
            )
            self.assertEqual(
                client.put(path, headers=admin, json=policy).status_code, 409
            )
            policy["quota"] = 1000
            self.assertEqual(
                client.put(path, headers=admin, json=policy).status_code, 200
            )
            snapshot = client.get("/api/state", headers=admin).json()
            self.assertEqual(snapshot["keys"][0]["used"], 10)
            self.assertEqual(snapshot["requests"][0]["status"], "completed")
            self.assertEqual(snapshot["requests"][0]["cost"], 2400)
            client.delete(f"/api/keys/{row['id']}", headers=admin)
            self.assertEqual(chat().status_code, 401)
            headers = issue(200000)
            self.assertEqual(
                chat(messages=[dict(role="user", content="a" * 80000)]).status_code, 429
            )
            forward.side_effect = httpx.TimeoutException("timeout")
            self.assertEqual(chat().status_code, 502)
            self.assertEqual(
                client.get("/api/state", headers=admin).json()["keys"][0]["used"], 94
            )

    def test_manage_keys(self):
        client = TestClient(gateway.app)
        admin = {"Authorization": "Bearer " + admin_token}

        def create(path, **body):
            res = client.post("/api/" + path, headers=admin, json=body)
            self.assertEqual(res.status_code, 200)
            return res.json()

        def state():
            return client.get("/api/state", headers=admin).json()

        team = create("teams", name="Ops")
        user = create("members", name="Sam", team=team["id"])
        original = create(
            "keys",
            member=user["id"],
            name="Dev",
            model="gpt-4o-mini",
            quota=500,
            cents=10,
        )["key"]
        key = state()["keys"][0]
        path = f"/api/keys/{key['id']}"
        headers = {"Authorization": "Bearer " + original}
        policy = dict(
            name="QA",
            model="gpt-4.1-mini",
            quota=1000,
            cents=50,
            paused=True,
            version=1,
        )
        self.assertEqual(
            client.put(path, headers=headers, json=policy).status_code, 401
        )
        self.assertEqual(client.put(path, headers=admin, json=policy).status_code, 200)
        self.assertEqual(client.get("/v1/models", headers=headers).status_code, 401)
        self.assertEqual(client.put(path, headers=admin, json=policy).status_code, 409)
        policy.update(version=2, paused=False)
        self.assertEqual(client.put(path, headers=admin, json=policy).status_code, 200)
        self.assertEqual(
            client.get("/v1/models", headers=headers).json()["data"][0]["id"],
            "gpt-4.1-mini",
        )
        response = client.post(path + "/rotate?version=3", headers=admin)
        replacement = response.json()["key"]
        self.assertEqual(client.get("/v1/models", headers=headers).status_code, 401)
        self.assertEqual(
            client.get(
                "/v1/models", headers={"Authorization": "Bearer " + replacement}
            ).status_code,
            200,
        )
        snapshot = state()
        for sensitive in (original, replacement, "digest"):
            self.assertNotIn(sensitive, str(snapshot))
        self.assertEqual(snapshot["events"][0]["action"], "Key rotated")
        self.assertEqual(snapshot["keys"][0]["budget"], 500000000)
        self.assertEqual(
            client.delete(path + "?version=4", headers=admin).status_code, 200
        )
        self.assertEqual(
            client.put(path, headers=admin, json={**policy, "version": 5}).status_code,
            409,
        )


class DatabaseSetupTest(unittest.TestCase):
    def test_upgrade_existing_key(self):
        from backend.services.keys import generate, lookup
        from backend.storage import db, migrate

        with db() as conn:
            conn.execute("CREATE SCHEMA legacy")
            conn.execute("SET LOCAL search_path TO legacy")
            conn.execute(Path("backend/migrations/001_initial.sql").read_text())
            token, digest = generate()
            conn.execute("INSERT INTO teams(name) VALUES ('Engineering')")
            conn.execute("INSERT INTO members(name,team) VALUES ('Sam',1)")
            conn.execute(
                """INSERT INTO access_keys(member,digest,prefix,model,budget,quota,spent,used)
                VALUES(1,%s,%s,'gpt-4o-mini',100000000,1000,900,12)""",
                (digest, token[:14]),
            )
            migrate(conn)
            migrate(conn)
            key = lookup(conn, token)
            self.assertEqual((key["version"], key["used"], key["spent"]), (1, 12, 900))
            self.assertEqual(key["name"], "Default")

    def test_create_then_reuse(self):
        from psycopg.conninfo import conninfo_to_dict

        from backend.database import prepare_database

        server = conninfo_to_dict(test_pg.get_uri())
        settings = {
            "POSTGRES_HOST": server["host"],
            "POSTGRES_PORT": server.get("port", "5432"),
            "POSTGRES_USER": server["user"],
            "POSTGRES_DB": "gateway_test",
            "POSTGRES_PASSWORD": "test only",
        }
        with patch.dict(os.environ, settings):
            with psycopg.connect(prepare_database()) as conn:
                conn.execute("CREATE TABLE startup_check (id int)")
            with psycopg.connect(prepare_database()) as conn:
                self.assertEqual(
                    conn.execute("SELECT count(*) FROM startup_check").fetchone(), (0,)
                )
