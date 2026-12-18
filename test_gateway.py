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
import gateway


class AccessTest(unittest.TestCase):
    def test_lifecycle(self):
        client = TestClient(gateway.app)
        admin = {"Authorization": "Bearer " + gateway.admin_token}
        self.assertEqual(client.get("/api/state").status_code, 401)

        def create(route, **body):
            response = client.post("/api/" + route, headers=admin, json=body)
            self.assertEqual(response.status_code, 200)
            return response.json()

        team = create("teams", name="Dev")["id"]
        member = create("members", team=team, name="N")["id"]
        model = "gpt-4o-mini"

        def issue(quota):
            key = create("keys", member=member, cents=1, model=model, quota=quota)["key"]
            return {"Authorization": "Bearer " + key}

        headers = issue(100)
        self.assertEqual(client.get("/v1/models", headers=headers).json()["data"][0]["id"], model)
        self.assertEqual(client.get("/api/state", headers=headers).status_code, 401)

        def chat(**kwargs):
            body = dict(model=model, messages=[dict(role="user", content="hi")], max_tokens=60)
            return client.post("/v1/chat/completions", headers=headers, json=body | kwargs)

        with patch("gateway.httpx.post") as forward:
            self.assertEqual(chat(model="other").status_code, 403)
            self.assertEqual(chat(stream=True).status_code, 422)
            self.assertEqual(chat(max_tokens=100).status_code, 429)
            forward.assert_not_called()

            def reply(url, **kwargs):
                self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-internal")
                self.assertEqual(kwargs["json"]["model"], "openai/" + model)
                self.assertEqual(chat().status_code, 429)
                return httpx.Response(200, request=httpx.Request("POST", url),
                                      json=dict(choices=[{"index": 0}],
                                                usage=dict(prompt_tokens=8, completion_tokens=2)))

            forward.side_effect = reply
            self.assertEqual(chat().status_code, 200)
            row = client.get("/api/state", headers=admin).json()["keys"][0]
            self.assertEqual((row["used"], row["spent"]), (10, 2400))
            client.delete(f"/api/keys/{row['id']}", headers=admin)
            self.assertEqual(chat().status_code, 401)
            headers = issue(200000)
            self.assertEqual(chat(messages=[dict(role="user", content="a"*80000)]).status_code, 429)
            forward.side_effect = httpx.TimeoutException("timeout")
            self.assertEqual(chat().status_code, 502)
            self.assertEqual(client.get("/api/state", headers=admin).json()["keys"][0]["used"], 94)


class DatabaseSetupTest(unittest.TestCase):
    def test_create_then_reuse(self):
        from database import prepare_database
        from psycopg.conninfo import conninfo_to_dict

        server = conninfo_to_dict(test_pg.get_uri())
        settings = {"POSTGRES_HOST": server["host"], "POSTGRES_PORT": server.get("port", "5432"),
                    "POSTGRES_USER": server["user"], "POSTGRES_DB": "gateway_test",
                    "POSTGRES_PASSWORD": "test only"}
        with patch.dict(os.environ, settings):
            with gateway.psycopg.connect(prepare_database()) as conn:
                conn.execute("CREATE TABLE startup_check (id int)")
            with gateway.psycopg.connect(prepare_database()) as conn:
                self.assertEqual(conn.execute("SELECT count(*) FROM startup_check").fetchone(), (0,))
