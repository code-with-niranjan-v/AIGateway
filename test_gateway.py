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

        with patch("gateway.httpx.post") as forward:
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


class DatabaseSetupTest(unittest.TestCase):
    def test_create_then_reuse(self):
        from database import prepare_database
        from psycopg.conninfo import conninfo_to_dict

        server = conninfo_to_dict(test_pg.get_uri())
        settings = {
            "POSTGRES_HOST": server["host"],
            "POSTGRES_PORT": server.get("port", "5432"),
            "POSTGRES_USER": server["user"],
            "POSTGRES_DB": "gateway_test",
            "POSTGRES_PASSWORD": "test only",
        }
        with patch.dict(os.environ, settings):
            with gateway.psycopg.connect(prepare_database()) as conn:
                conn.execute("CREATE TABLE startup_check (id int)")
            with gateway.psycopg.connect(prepare_database()) as conn:
                self.assertEqual(
                    conn.execute("SELECT count(*) FROM startup_check").fetchone(), (0,)
                )


class ToolTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(gateway.app)
        self.admin = {"Authorization": "Bearer " + gateway.admin_token}

        def create(path, **body):
            response = self.client.post("/api/" + path, headers=self.admin, json=body)
            self.assertEqual(response.status_code, 200)
            return response.json()

        team = create("teams", name=self._testMethodName)
        member = create("members", name="User", team=team["id"])
        self.policy = dict(model="gpt-4o-mini", quota=10000, cents=20)
        token = create("keys", member=member["id"], **self.policy)["key"]
        self.headers = {"Authorization": "Bearer " + token}
        self.path = "/api/keys/" + str(self.row()["id"])
        self.choice = {"type": "function", "function": {"name": "get_time"}}
        self.body = dict(
            model=self.policy["model"],
            messages=[{"role": "user", "content": "Time?"}],
            tools=[
                {
                    "type": "function",
                    "function": {
                        "name": "get_time",
                        "parameters": {
                            "type": "object",
                            "properties": {},
                            "additionalProperties": False,
                        },
                        "strict": True,
                    },
                }
            ],
            tool_choice=self.choice,
            parallel_tool_calls=False,
        )

    def row(self):
        return self.client.get("/api/state", headers=self.admin).json()["keys"][0]

    def chat(self, **changes):
        return self.client.post(
            "/v1/chat/completions", headers=self.headers, json=self.body | changes
        )

    @patch("gateway.httpx.post")
    def test_round_trip(self, forward):
        calls = [
            dict(id=i, type="function", function=dict(name="get_time", arguments="{}"))
            for i in ("first", "second")
        ]
        assistant = dict(role="assistant", content=None, tool_calls=calls)

        def reply(message, reason):
            return httpx.Response(
                200,
                request=httpx.Request("POST", "http://localhost"),
                json={
                    "choices": [{"message": message, "finish_reason": reason}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 20},
                },
            )

        forward.side_effect = [
            reply(assistant, "tool_calls"),
            reply(dict(role="assistant", content="Noon"), "stop"),
        ]
        result = self.chat(parallel_tool_calls=True)
        self.assertEqual(result.status_code, 200)
        payload = forward.call_args.kwargs["json"]
        self.assertEqual(payload["tools"], self.body["tools"])
        self.assertEqual(payload["tool_choice"], self.choice)
        self.assertTrue(payload["parallel_tool_calls"])
        self.assertEqual(result.json()["choices"][0]["message"], assistant)
        history = (
            self.body["messages"]
            + [assistant]
            + [dict(role="tool", tool_call_id=c["id"], content="12:00") for c in calls]
        )
        final = self.chat(messages=history, tool_choice="auto")
        self.assertEqual(final.json()["choices"][0]["message"]["content"], "Noon")
        self.assertEqual(forward.call_args.kwargs["json"]["messages"], history)
        self.assertEqual(self.row()["used"], 240)
        self.assertEqual(self.row()["spent"], 54000)
        edit = dict(**self.policy, version=1, allow_tools=False)
        self.assertEqual(
            self.client.put(
                self.path, headers=self.admin, json=edit | {"quota": 239}
            ).status_code,
            409,
        )
        self.assertEqual(
            self.client.put(self.path, headers=self.admin, json=edit).status_code, 200
        )
        self.assertEqual(self.chat(messages=history).status_code, 403)
        self.assertEqual(forward.call_count, 2)

    @patch("gateway.httpx.post")
    def test_policy(self, forward):
        edit = dict(
            model="gpt-4.1-mini", version=1, allow_tools=False, cents=50, quota=600
        )
        self.assertEqual(
            self.client.put(self.path, headers=self.headers, json=edit).status_code, 401
        )
        self.assertEqual(
            self.client.put(self.path, headers=self.admin, json=edit).status_code, 200
        )
        self.assertEqual(
            self.client.put(self.path, headers=self.admin, json=edit).status_code, 409
        )
        self.assertEqual(self.chat().status_code, 403)
        self.body["model"] = edit["model"]
        self.assertEqual(self.chat().status_code, 403)
        edit.update(version=2, allow_tools=True)
        self.assertEqual(
            self.client.put(self.path, headers=self.admin, json=edit).status_code, 200
        )
        self.assertEqual(self.chat().status_code, 429)
        self.assertEqual(
            self.chat(
                messages=[dict(role="tool", tool_call_id="unknown", content="x")]
            ).status_code,
            422,
        )
        self.assertEqual(
            self.chat(
                tool_choice=dict(type="function", function=dict(name="missing"))
            ).status_code,
            422,
        )
        self.client.delete(self.path, headers=self.admin)
        self.assertEqual(
            self.client.put(
                self.path, headers=self.admin, json=edit | {"version": 3}
            ).status_code,
            409,
        )
        forward.assert_not_called()
