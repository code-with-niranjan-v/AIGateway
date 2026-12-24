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
            key = create(
                "keys",
                member=member,
                cents=1,
                model=model,
                quota=quota,
                dynamic_mode=False,
            )["key"]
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
            self.assertEqual(
                chat(stream_options={"include_usage": True}).status_code, 422
            )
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


class ToolTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(gateway.app)
        self.admin = {"Authorization": "Bearer " + admin_token}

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

    @patch("backend.services.inference.httpx.post")
    def test_dynamic_quota_and_edit(self, forward):
        from backend.models.chat import Chat

        self.assertTrue(self.row()["dynamic_mode"])
        bound = Chat(**self.body).input_bound()
        edit = dict(
            self.policy,
            quota=bound + 17,
            allow_tools=True,
            version=1,
            min_output_tokens=10,
        )
        self.assertEqual(
            self.client.put(self.path, headers=self.admin, json=edit).status_code, 200
        )
        forward.return_value = httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "length"}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 4},
            },
        )
        response = self.chat(max_completion_tokens=100)
        self.assertEqual(response.json()["choices"][0]["finish_reason"], "length")
        self.assertEqual(forward.call_args.kwargs["json"]["max_tokens"], 17)
        self.assertEqual(self.row()["used"], 9)
        self.assertEqual(self.chat().status_code, 429)
        forward.assert_called_once()
        self.assertEqual(self.chat(max_tokens=4).status_code, 200)
        self.assertEqual(forward.call_args.kwargs["json"]["max_tokens"], 4)
        self.assertEqual(self.chat().status_code, 429)

    @patch("backend.services.streaming.httpx.stream")
    def test_dynamic_stream_budget(self, forward):
        from contextlib import nullcontext
        from backend.models.chat import Chat
        from backend.storage import db

        bound = Chat(**self.body, stream=True).input_bound()
        with db() as c:
            c.execute(
                "UPDATE access_keys SET spent=budget-%s WHERE id=%s",
                (bound * 150 + 7 * 600 + 599, self.row()["id"]),
            )
        forward.return_value = nullcontext(
            httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                text='data: {"choices":[],"usage":{"prompt_tokens":2,"completion_tokens":3}}\n\ndata: [DONE]\n\n',
            )
        )
        self.assertEqual(self.chat(stream=True).status_code, 200)
        self.assertEqual(forward.call_args.kwargs["json"]["max_tokens"], 7)
        self.assertEqual(self.row()["used"], 5)
        self.assertEqual(self.latest_request()["cost"], 2100)

    @patch("backend.services.inference.httpx.post")
    @patch("backend.services.streaming.httpx.stream")
    def test_return_reasoning(self, stream, post):
        from contextlib import nullcontext

        self.assertEqual(self.configure(reasoning_effort="medium").status_code, 200)
        post.return_value = httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "answer",
                            "reasoning": "provider summary",
                        }
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 9},
            },
        )
        message = self.chat().json()["choices"][0]["message"]
        self.assertEqual(post.call_args.kwargs["json"]["reasoning_effort"], "medium")
        self.assertEqual(message["reasoning_content"], "provider summary")
        self.assertEqual(message["content"], "answer")
        self.assertNotIn("provider summary", str(self.latest_request()))
        stream.return_value = nullcontext(
            httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                text='data: {"error":null,"choices":[{"delta":{"thinking":"stream summary"}}]}\n\ndata: {"choices":[{"delta":{"content":"answer"}}],"usage":{"prompt_tokens":12,"completion_tokens":6}}\n\ndata: [DONE]\n\n',
            )
        )
        response = self.chat(
            messages=self.body["messages"]
            + [message, {"role": "user", "content": "more"}],
            stream=True,
            thinking={"type": "adaptive"},
        )
        self.assertIn('"reasoning_content": "stream summary"', response.text)
        self.assertIn('"content": "answer"', response.text)
        self.assertIn("data: [DONE]", response.text)
        self.assertNotIn('"error"', response.text)
        sent = stream.call_args.kwargs["json"]
        self.assertNotIn("reasoning_effort", sent)
        self.assertEqual(sent["thinking"], {"type": "adaptive"})
        self.assertEqual(sent["messages"][1]["reasoning"], "provider summary")
        self.assertNotIn("reasoning_content", sent["messages"][1])

    @patch.dict(os.environ, {"BEDROCK_COUNT_REGION": "us-east-1"})
    @patch("backend.services.token_count.client")
    @patch("backend.services.inference.httpx.post")
    def test_bedrock_count(self, post, aws):
        from botocore.exceptions import NoCredentialsError

        route = "/api/providers/bedrock"
        self.client.put(route, headers=self.admin, json={"enabled": True})
        self.addCleanup(
            self.client.put, route, headers=self.admin, json={"enabled": False}
        )
        model = "anthropic.claude-sonnet-4-6"
        edit = dict(model=model, version=1, allow_tools=True, cents=2, quota=10000)
        self.assertEqual(
            self.client.put(self.path, headers=self.admin, json=edit).status_code, 200
        )
        messages = [
            {"role": "system", "content": "brief"},
            {"role": "user", "content": "x" * 8000},
            {
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": "abc",
                        "type": "function",
                        "function": {"name": "get_time", "arguments": "{}"},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": "abc", "content": "noon"},
        ]
        aws.return_value.count_tokens.return_value = {"inputTokens": 2000}
        post.return_value = httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": "ok", "reasoning_content": "summary"}}
                ],
                "usage": {"prompt_tokens": 2000, "completion_tokens": 1},
            },
        )
        result = self.chat(model=model, messages=messages, max_tokens=4096)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(
            result.json()["choices"][0]["message"]["reasoning_content"], "summary"
        )
        sent = aws.return_value.count_tokens.call_args.kwargs
        self.assertEqual(sent["modelId"], model)
        payload = sent["input"]["converse"]
        self.assertEqual(payload["system"], [{"text": "brief"}])
        self.assertEqual(
            payload["toolConfig"]["tools"][0]["toolSpec"]["name"], "get_time"
        )
        self.assertEqual(
            payload["messages"][-1]["content"][0]["toolResult"]["toolUseId"], "abc"
        )
        self.assertEqual(post.call_args.kwargs["json"]["max_tokens"], 933)
        self.assertEqual(self.row()["spent"], 6015000)
        aws.return_value.count_tokens.side_effect = NoCredentialsError()
        with self.assertLogs("backend.services.token_count", level="WARNING"):
            self.assertEqual(
                self.chat(model=model, messages=messages, max_tokens=4096).status_code,
                429,
            )
        post.assert_called_once()
        self.assertEqual(self.chat(model=model, max_tokens=10).status_code, 200)
        self.assertEqual(aws.return_value.count_tokens.call_count, 2)

    def latest_log(self):
        listing = self.client.get("/api/logs", headers=self.admin)
        self.assertEqual(listing.status_code, 200, listing.text)
        row = listing.json()["items"][0]
        self.assertNotIn("client_messages", row)
        path = f"/api/logs/{row['id']}"
        self.assertEqual(self.client.get(path, headers=self.headers).status_code, 401)
        detail = self.client.get(path, headers=self.admin)
        self.assertEqual(detail.headers["cache-control"], "no-store")
        return detail.json()

    @patch("backend.services.inference.httpx.post")
    def test_chat_logs(self, forward):
        self.assertEqual(self.chat(unknown_field=True).status_code, 422)
        invalid = self.latest_log()
        self.assertIn("HTTP 422", invalid["error"])
        self.assertIn("Time?", invalid["client_messages"])
        self.assertEqual(
            self.client.get("/api/logs", headers=self.headers).status_code, 401
        )
        forward.return_value = httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "public answer",
                            "reasoning_content": "private thoughts",
                        }
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )
        self.assertEqual(
            self.chat(
                messages=[{"role": "user", "content": "hello sk-aig-sample"}]
            ).status_code,
            200,
        )
        row = self.latest_log()
        self.assertIn("hello", row["client_messages"])
        self.assertIn("public answer", row["provider_response"])
        self.assertNotIn("private thoughts", str(row))
        self.assertNotIn("sk-aig-sample", str(row))
        self.assertNotIn(
            "public answer", self.client.get("/api/state", headers=self.admin).text
        )
        self.assertEqual(self.chat(model="denied-test").status_code, 403)
        row = self.latest_log()
        self.assertEqual(row["error"], "Model not permitted")
        self.assertIsNone(row["request_id"])
        items = self.client.get(
            "/api/logs?q=denied-test&failed=true", headers=self.admin
        ).json()["items"]
        self.assertEqual(items[0]["id"], row["id"])

    def latest_request(self):
        return self.client.get("/api/state", headers=self.admin).json()["history"][0]

    @patch("backend.services.inference.httpx.post")
    def test_error_details(self, forward):
        message = "Unsupported parameter parallel_tool_calls"
        forward.return_value = httpx.Response(
            400,
            json={
                "error": {"message": message, "failed_generation": "private payload"}
            },
        )
        response = self.chat()
        self.assertEqual(response.status_code, 502)
        self.assertNotIn(message, response.text)
        self.assertEqual(self.latest_log()["error_message"], message)
        row = self.latest_request()
        self.assertEqual(
            (row["upstream_status"], row["error_message"], row["status"], row["cost"]),
            (400, message, "Rejected", 0),
        )
        for unsafe in ("Bearer gsk_private", "Invalid content Time?", "bad\0value"):
            forward.return_value = httpx.Response(
                400, json={"error": {"message": unsafe}}
            )
            self.assertEqual(self.chat().status_code, 502)
            self.assertNotIn(unsafe, self.latest_request()["error_message"])
        self.assertEqual(self.row()["used"], 0)
        forward.return_value = httpx.Response(503, text="private payload")
        self.assertEqual(self.chat().status_code, 502)
        row = self.latest_request()
        self.assertEqual((row["status"], row["upstream_status"]), ("Reserved", 503))
        self.assertNotIn("private payload", row["error_message"])

    @patch("backend.services.streaming.httpx.stream")
    def test_stream_error_details(self, forward):
        from contextlib import nullcontext

        forward.return_value = nullcontext(
            httpx.Response(
                429,
                stream=httpx.ByteStream(b'{"error":{"message":"Rate limit reached"}}'),
            )
        )
        self.assertEqual(self.chat(stream=True).status_code, 502)
        row = self.latest_request()
        self.assertEqual(
            (row["error_message"], row["upstream_status"]), ("Rate limit reached", 429)
        )
        forward.return_value = nullcontext(
            httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                text='data: {"error":{"message":"Tool call failed"}}\n\n',
            )
        )
        self.assertEqual(self.chat(stream=True).status_code, 200)
        self.assertEqual(self.latest_request()["error_message"], "Tool call failed")

        forward.return_value = nullcontext(
            httpx.Response(
                200,
                headers={"content-type": "text/event-stream"},
                text='event: error\ndata: {"error":{"statusCode":"429","message":"Provider quota exhausted"}}\n\n',
            )
        )
        result = self.chat(stream=True)
        self.assertIn("Upstream HTTP 429", result.text)
        self.assertNotIn("Provider quota exhausted", result.text)
        row = self.latest_request()
        self.assertEqual(
            (row["upstream_status"], row["error_message"]),
            (429, "Provider quota exhausted"),
        )

    def test_omniroute_statusless_errors(self):
        from backend.services.request_errors import stream_failure

        for code, expected in (
            ("invalid_api_key", "authentication"),
            ("model_not_found", "model or endpoint"),
            ("model_cooldown", "rate limit"),
            ("gateway_timeout", "timed out"),
            ("private-code", "Unclassified"),
        ):
            error = {"code": code, "message": "Bearer sensitive"}
            history, status, client = stream_failure({"error": error}, {})
            self.assertIsNone(status)
            self.assertIn(expected, client)
            self.assertEqual(history, client)
            self.assertNotIn("private-code", client)
            self.assertNotIn("sensitive", client)

    @patch("backend.services.inference.check_provider")
    @patch("backend.services.streaming.httpx.stream")
    def test_bedrock_kimi_proxy(self, forward, provider):
        from contextlib import nullcontext
        from backend.storage import db

        model = "moonshotai.kimi-k2.5"
        provider.return_value = {
            "provider": "bedrock",
            "input_rate": 150,
            "output_rate": 600,
        }
        with db() as c:
            c.execute(
                "UPDATE access_keys SET model=%s WHERE id=%s", (model, self.row()["id"])
            )
        for effort, expected in [(None, "high"), ("medium", "medium"), ("none", None)]:
            forward.return_value = nullcontext(
                httpx.Response(
                    200,
                    headers={"content-type": "text/event-stream"},
                    text=(
                        'data: {"choices":[{"delta":{"reasoning_content":"summary"}}]}\n\n'
                        if expected
                        else ""
                    )
                    + 'data: {"choices":[{"delta":{"content":"answer"}}],"usage":{"prompt_tokens":2,"completion_tokens":3}}\n\ndata: [DONE]\n\n',
                )
            )
            response = self.chat(
                model=model,
                tools=None,
                tool_choice=None,
                parallel_tool_calls=None,
                stream=True,
                reasoning_effort=effort,
            )
            self.assertEqual(response.status_code, 200, response.text)
            body = forward.call_args.kwargs["json"]
            self.assertEqual(body["model"], "bedrock/" + model)
            self.assertEqual(
                body.get("additionalModelRequestFields"),
                {"reasoning_config": expected} if expected else None,
            )
            self.assertNotIn("thinking", body)
            self.assertNotIn("reasoning_effort", body)
            self.assertEqual("summary" in response.text, bool(expected))
            self.assertIn("answer", response.text)

    def test_bedrock_kimi_thinking(self):
        from backend.models.chat import Chat
        from backend.services.reasoning import provider_body, provider_settings

        for effort, expected in [
            (None, "enabled"),
            ("high", "enabled"),
            ("none", "disabled"),
        ]:
            request = Chat(
                model="moonshot.kimi-k2.5",
                messages=self.body["messages"],
                stream=True,
                reasoning_effort=effort,
            )
            body = provider_body(provider_settings(request, "bedrock"), "bedrock")
            self.assertEqual(
                body["additionalModelRequestFields"], {"thinking": {"type": expected}}
            )
            self.assertNotIn("thinking", body)
            self.assertNotIn("reasoning_effort", body)
            self.assertTrue(body["stream"])
            self.assertNotIn(
                "additionalModelRequestFields", provider_body(request, "other")
            )

    def test_moonshot_thinking(self):
        from backend.models.chat import Chat
        from backend.services.reasoning import provider_settings

        request = Chat(
            model="kimi-k2.5",
            messages=self.body["messages"],
            stream=True,
            temperature=0.2,
        )
        native = provider_settings(request, "moonshot")
        self.assertTrue(native.stream)
        self.assertEqual(native.thinking.type, "enabled")
        self.assertIsNone(native.temperature)
        self.assertIs(provider_settings(request, "other"), request)
        request.reasoning_effort = "none"
        disabled = provider_settings(request, "moonshot")
        self.assertEqual(disabled.thinking.type, "disabled")
        self.assertIsNone(disabled.reasoning_effort)

    @patch("backend.services.inference.httpx.post")
    def test_round_limit(self, forward):
        forward.return_value = httpx.Response(
            200,
            request=httpx.Request("POST", "http://localhost"),
            json={
                "choices": [{"message": {"content": "ok"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 1},
            },
        )
        history = list(self.body["messages"])

        def append_round(count=1):
            calls = [
                dict(
                    id=f"{len(history)}-{i}",
                    type="function",
                    function=dict(name="get_time", arguments="{}"),
                )
                for i in range(count)
            ]
            history.append(dict(role="assistant", content=None, tool_calls=calls))
            history.extend(
                dict(role="tool", tool_call_id=c["id"], content="12:00") for c in calls
            )

        def choice():
            res = self.chat(messages=history, tool_choice="required")
            self.assertEqual(res.status_code, 200, res.text)
            return forward.call_args.kwargs["json"]["tool_choice"]

        def edit(limit):
            policy = dict(
                **self.policy,
                version=self.row()["version"],
                allow_tools=True,
                max_tool_rounds=limit,
            )
            return self.client.put(
                self.path, headers=self.admin, json=policy
            ).status_code

        self.assertIsNone(self.row()["max_tool_rounds"])
        append_round(3)
        for _ in range(4):
            append_round()
        self.assertEqual(choice(), "required")  # sixth round is allowed
        self.assertEqual(edit(0), 422)
        self.assertEqual(edit(6), 200)
        self.assertEqual(choice(), "required")
        append_round()
        self.assertEqual(choice(), "none")
        self.assertEqual(edit(None), 200)
        self.assertEqual(choice(), "required")
        self.assertEqual(edit(1), 200)
        history.append(dict(role="user", content="Another question"))
        self.assertEqual(choice(), "required")
        append_round()
        self.assertEqual(choice(), "none")

    def test_long_history(self):
        from backend.models.chat import Chat

        history = list(self.body["messages"])
        for i in range(60):
            history.extend(
                [
                    dict(
                        role="assistant",
                        tool_calls=[
                            dict(
                                id=str(i),
                                type="function",
                                function=dict(name="get_time", arguments="{}"),
                            )
                        ],
                    ),
                    dict(role="tool", tool_call_id=str(i), content="12:00"),
                ]
            )
        data = Chat(**(self.body | {"messages": history}))
        self.assertEqual(data.tool_rounds(), 60)

    @patch("backend.services.inference.httpx.post")
    def test_sdk_options(self, forward):
        response = self.chat(unknown_setting="private-value")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["param"], "unknown_setting")
        self.assertNotIn("private-value", response.text)
        self.assertEqual(self.chat(n=2).status_code, 422)
        forward.assert_not_called()
        forward.return_value = httpx.Response(
            200,
            request=httpx.Request("POST", "http://localhost"),
            json={
                "choices": [{"message": {"content": "ok"}}],
                "usage": {"prompt_tokens": 7, "completion_tokens": 2},
            },
        )
        history = [
            {"role": "user", "content": [{"type": "text", "text": "Time?"}]},
            {
                "role": "assistant",
                "refusal": None,
                "annotations": [],
                "function_call": None,
                "tool_calls": [
                    {
                        "id": "clock",
                        "type": "function",
                        "index": 0,
                        "function": {"name": "get_time", "arguments": "{}"},
                    }
                ],
            },
            {
                "role": "tool",
                "name": "get_time",
                "tool_call_id": "clock",
                "content": "12:00",
            },
        ]
        response = self.chat(
            messages=history,
            top_p=1,
            n=1,
            stop=["END"],
            frequency_penalty=0,
            store=False,
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(
            "index", forward.call_args.kwargs["json"]["messages"][1]["tool_calls"][0]
        )
        response = self.client.post(
            "/v1/chat/completions",
            headers=self.headers,
            json={
                "messages": self.body["messages"],
                "model": self.body["model"],
                "functions": [{"name": "get_time"}],
                "function_call": {"name": "get_time"},
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(forward.call_args.kwargs["json"]["tool_choice"], self.choice)

    def configure(self, **settings):
        payload = dict(
            **self.policy,
            version=self.row()["version"],
            allow_tools=True,
            settings=settings,
        )
        return self.client.put(self.path, headers=self.admin, json=payload)

    @patch("backend.services.inference.httpx.post")
    def test_request_settings(self, forward):
        forward.return_value = httpx.Response(
            200,
            request=httpx.Request("POST", "http://localhost"),
            json={
                "choices": [{"message": {"content": "ok"}}],
                "usage": {"prompt_tokens": 40, "completion_tokens": 8},
            },
        )
        self.assertEqual(
            self.configure(
                default_output_tokens=1000, max_output_tokens=900
            ).status_code,
            422,
        )
        self.assertEqual(self.configure(max_tools=0).status_code, 422)
        self.assertEqual(
            self.configure(
                max_output_tokens=8000,
                default_output_tokens=700,
                max_tools=None,
                max_parallel_calls=1,
                timeout_seconds=42,
                temperature=0.7,
                allow_streaming=False,
                tool_choice="auto",
            ).status_code,
            200,
        )
        self.assertEqual(self.chat(stream=True).status_code, 403)
        self.assertEqual(self.chat(max_tokens=8001).status_code, 400)
        forward.assert_not_called()
        self.assertEqual(
            self.chat(tool_choice=None, parallel_tool_calls=True).status_code, 200
        )
        sent = forward.call_args.kwargs
        self.assertEqual(sent["timeout"], 42)
        self.assertEqual(sent["json"]["max_tokens"], 700)
        self.assertEqual(sent["json"]["temperature"], 0.7)
        self.assertEqual(sent["json"]["tool_choice"], "auto")
        self.assertFalse(sent["json"]["parallel_tool_calls"])
        self.assertEqual(
            self.chat(max_completion_tokens=5000, temperature=0).status_code, 200
        )
        self.assertEqual(forward.call_args.kwargs["json"]["temperature"], 0)
        options = self.client.get("/v1/models", headers=self.headers).json()["data"][0][
            "capabilities"
        ]
        self.assertIsNone(options["max_tools"])
        self.assertEqual(options["max_output_tokens"], 8000)
        prev = self.row()
        self.assertEqual(
            self.client.put(
                self.path,
                headers=self.admin,
                json=dict(**self.policy, allow_tools=True, version=prev["version"]),
            ).status_code,
            200,
        )
        self.assertEqual(self.row()["settings"], prev["settings"])

    @patch("backend.services.inference.httpx.post")
    def test_limit_rejections(self, forward):
        calls = [
            {
                "id": str(i),
                "type": "function",
                "function": {"name": "get_time", "arguments": "{}"},
            }
            for i in range(2)
        ]
        messages = (
            self.body["messages"]
            + [dict(role="assistant", tool_calls=calls)]
            + [dict(role="tool", tool_call_id=c["id"], content="ok") for c in calls]
        )
        tools = self.body["tools"] + [
            {"type": "function", "function": {"name": "second"}}
        ]
        for name in [
            "max_tools",
            "max_input_tokens",
            "max_messages",
            "max_parallel_calls",
            "max_message_chars",
            "max_argument_chars",
        ]:
            with self.subTest(name=name):
                self.assertEqual(self.configure(**{name: 1}).status_code, 200)
                r = self.chat(messages=messages, tools=tools)
                self.assertEqual(r.status_code, 400)
                self.assertIn(name, r.json()["error"]["message"])
        forward.assert_not_called()
        self.assertEqual(self.row()["used"], 0)

    @patch("backend.services.inference.httpx.post")
    def test_arbitrary_tool_names(self, forward):
        name = "mcp:files.读 文件/" + "x" * 80
        tools = [
            {"type": "function", "function": {"name": n}}
            for n in (name, "get_time", "a:b", "a.b", "")
        ]
        choice = {"type": "function", "function": {"name": name}}

        def reply(*args, **kwargs):
            body = kwargs["json"]
            names = [t["function"]["name"] for t in body["tools"]]
            self.assertEqual(len(set(names)), len(tools))
            self.assertEqual(names[1], "get_time")
            for n in names:
                self.assertRegex(n, r"^[a-zA-Z0-9_-]{1,64}$")
            self.assertEqual(body["tool_choice"]["function"]["name"], names[0])
            if len(body["messages"]) > 1:
                self.assertEqual(
                    body["messages"][1]["tool_calls"][0]["function"]["name"], names[0]
                )
                self.assertEqual(body["messages"][2]["name"], names[0])
            call = {
                "id": "abc",
                "type": "function",
                "function": {"name": names[0], "arguments": "{}"},
            }
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {"message": {"role": "assistant", "tool_calls": [call]}}
                    ],
                    "usage": {"prompt_tokens": 5, "completion_tokens": 2},
                },
            )

        forward.side_effect = reply
        resp = self.chat(tools=tools, tool_choice=choice)
        self.assertEqual(resp.status_code, 200, resp.text)
        message = resp.json()["choices"][0]["message"]
        self.assertEqual(message["tool_calls"][0]["function"]["name"], name)
        self.assertIn(name, self.latest_log()["provider_response"])
        history = [
            *self.body["messages"],
            message,
            {"role": "tool", "tool_call_id": "abc", "name": name, "content": "ok"},
        ]
        self.assertEqual(
            self.chat(messages=history, tools=tools, tool_choice=choice).status_code,
            200,
        )

    @patch("backend.services.streaming.httpx.stream")
    def test_stream_alias_fragments(self, forward):
        import json
        from contextlib import nullcontext

        def stream(*args, **kwargs):
            name = kwargs["json"]["tools"][0]["function"]["name"]

            def chunk(part):
                call = {"index": 0, "function": {"name": part}}
                return (
                    "data: "
                    + json.dumps({"choices": [{"delta": {"tool_calls": [call]}}]})
                    + "\n\n"
                )

            raw = (
                chunk(name[:4])
                + chunk(name[4:])
                + 'data: {"choices":[],"usage":{"prompt_tokens":2,"completion_tokens":4}}\n\ndata: [DONE]\n\n'
            )
            return nullcontext(
                httpx.Response(
                    200, text=raw, headers={"content-type": "text/event-stream"}
                )
            )

        forward.side_effect = stream
        name = "filesystem:read_file"
        self.body["tools"][0]["function"]["name"] = name
        response = self.chat(stream=True, tool_choice="auto")
        self.assertIn(name, response.text)
        self.assertNotIn("fn_f", response.text)
        self.assertIn(name, self.latest_log()["provider_response"])

    @patch("backend.services.streaming.httpx.stream")
    def test_stream_tools(self, forward):
        import json
        from contextlib import nullcontext

        self.assertEqual(self.configure(timeout_seconds=37).status_code, 200)
        call = {
            "index": 0,
            "type": "function",
            "id": "call_1",
            "function": {"name": "get_time", "arguments": "{"},
        }
        chunks = [
            {
                "model": "openai/gpt-4o-mini",
                "choices": [{"index": 0, "delta": {"tool_calls": [call]}}],
            },
            {
                "choices": [
                    {
                        "index": 0,
                        "delta": {
                            "tool_calls": [{"index": 0, "function": {"arguments": "}"}}]
                        },
                        "finish_reason": "tool_calls",
                    }
                ]
            },
            {"choices": [], "usage": {"prompt_tokens": 111, "completion_tokens": 9}},
        ]
        raw = (
            "".join("data: " + json.dumps(c) + "\n\n" for c in chunks)
            + "data: [DONE]\n\n"
        )

        def stream(status=200, text=raw):
            return nullcontext(
                httpx.Response(
                    status,
                    text=text,
                    headers={"content-type": "text/event-stream"},
                    request=httpx.Request("POST", "http://localhost"),
                )
            )

        forward.side_effect = [
            stream(),
            stream(),
            stream(400),
            stream(text=raw.split("data: [DONE]")[0]),
        ]
        response = self.chat(
            stream=True,
            stream_options={"include_usage": True},
            max_completion_tokens=100,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            response.headers["content-type"].startswith("text/event-stream")
        )
        logged = self.latest_log()
        self.assertIn("get_time", logged["provider_response"])
        self.assertIn("{}", logged["provider_response"])
        self.assertIsNone(logged["error"])
        events = [
            line[6:] for line in response.text.splitlines() if line.startswith("data: ")
        ]
        self.assertEqual(events[-1], "[DONE]")
        chunks[0]["model"] = "gpt-4o-mini"
        self.assertEqual([json.loads(line) for line in events[:-1]], chunks)
        sent = forward.call_args.kwargs["json"]
        self.assertEqual(forward.call_args.kwargs["timeout"], 37)
        self.assertEqual(sent["max_tokens"], 100)
        self.assertEqual(sent["tools"], self.body["tools"])
        self.assertEqual(self.row()["used"], 120)
        self.assertNotIn('"usage"', self.chat(stream=True).text)
        self.assertEqual(self.row()["used"], 240)
        self.assertEqual(self.chat(stream=True).status_code, 502)
        self.assertEqual(self.row()["used"], 240)
        self.assertIn("Incomplete", self.chat(stream=True).text)
        self.assertGreater(self.row()["used"], 240)

    @patch("backend.services.inference.httpx.post")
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

    @patch("backend.services.inference.httpx.post")
    def test_policy(self, forward):
        edit = dict(
            model="gpt-4.1-mini",
            version=1,
            allow_tools=False,
            cents=50,
            quota=600,
            dynamic_mode=False,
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


class ExampleTests(unittest.TestCase):
    def test_final_answer_after_five_tool_rounds(self):
        from examples.tool_loop import run

        def serve(request):
            import json

            if request.method == "GET":
                return httpx.Response(
                    200,
                    json={
                        "data": [
                            {
                                "id": "test",
                                "capabilities": {
                                    "max_tool_rounds": 5,
                                    "tool_calling": True,
                                },
                            }
                        ]
                    },
                )
            body = json.loads(request.content)
            count = sum(m["role"] == "tool" for m in body["messages"])
            if count < 5:
                self.assertIn("tools", body)
                message = {
                    "tool_calls": [
                        dict(
                            id=str(count),
                            type="function",
                            function={"name": "utc_time", "arguments": "{}"},
                        )
                    ]
                }
            else:
                self.assertNotIn("tools", body)
                message = {"content": "Done"}
            return httpx.Response(200, json={"choices": [{"message": message}]})

        with httpx.Client(
            base_url="http://test/v1/", transport=httpx.MockTransport(serve)
        ) as client:
            self.assertEqual(run(client, "Check the time"), "Done")


class ConsoleTest(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(
            gateway.app, headers={"Authorization": "Bearer " + admin_token}
        )

    def test_rotation_and_privacy(self):
        c = self.client
        team = c.post("/api/teams", json={"name": "Rotation team"}).json()["id"]
        member = c.post("/api/members", json={"team": team, "name": "Owner"}).json()[
            "id"
        ]
        data = {
            "member": member,
            "name": "Console",
            "model": "gpt-4o-mini",
            "quota": 10000,
            "cents": 100,
        }
        issued = c.post("/api/keys", json=data).json()
        url = f"/api/keys/{issued['id']}/rotate?version=1"
        rotated = c.post(url)
        self.assertEqual(rotated.headers["cache-control"], "no-store")
        self.assertEqual(c.post(url).status_code, 409)
        for key, status in [(issued["key"], 401), (rotated.json()["key"], 200)]:
            self.assertEqual(
                c.get(
                    "/v1/models", headers={"Authorization": "Bearer " + key}
                ).status_code,
                status,
            )
            self.assertNotIn(key, c.get("/api/state").text)
        self.assertEqual(
            c.get("/api/state").json()["audit"][0]["action"], "Rotated key"
        )

    @patch("backend.services.inference.httpx.post")
    def test_bedrock_and_usage(self, forward):
        c = self.client
        route = "/api/providers/bedrock"
        self.assertEqual(
            TestClient(gateway.app).put(route, json={"enabled": True}).status_code, 401
        )
        team = c.post("/api/teams", json={"name": "Bedrock team"}).json()["id"]
        member = c.post("/api/members", json={"team": team, "name": "Owner"}).json()[
            "id"
        ]
        model = "anthropic.claude-sonnet-4-6"
        data = {"member": member, "model": model, "quota": 10000, "cents": 100}
        self.assertEqual(c.post("/api/keys", json=data).status_code, 403)
        self.addCleanup(c.put, route, json={"enabled": False})
        c.put(route, json={"enabled": True})
        key = c.post("/api/keys", json=data).json()["key"]
        forward.return_value = httpx.Response(
            200,
            request=httpx.Request("POST", "http://localhost"),
            json={
                "choices": [{"message": {"content": "ok"}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 3},
            },
        )

        def send():
            return c.post(
                "/v1/chat/completions",
                headers={"Authorization": "Bearer " + key},
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": "private message 1243"}],
                },
            )

        self.assertEqual(send().status_code, 200)
        self.assertEqual(forward.call_args.kwargs["json"]["model"], "bedrock/" + model)
        result = c.get("/api/state")
        self.assertNotIn("private message 1243", result.text)
        usage = result.json()["history"][0]
        self.assertEqual(
            (usage["tokens"], usage["cost"], usage["status"]), (8, 60000, "Settled")
        )
        c.put(route, json={"enabled": False})
        self.assertEqual(send().status_code, 403)
        forward.assert_called_once()

    def test_enterprise_database_login(self):
        from backend.storage import db

        with db() as c:
            c.execute("CREATE SCHEMA legacy; SET search_path=legacy")
            migrations = sorted(Path("backend/migrations").glob("*.sql"))
            c.execute(migrations[0].read_text())
            c.execute("""
                CREATE TABLE requests(id bigserial PRIMARY KEY, at timestamptz DEFAULT now(),
                    key_id int REFERENCES access_keys, model text NOT NULL,
                    status text NOT NULL, tokens bigint NOT NULL, cost bigint NOT NULL);
                CREATE TABLE audit_events(id bigserial PRIMARY KEY, at timestamptz DEFAULT now(),
                    action text NOT NULL, target int NOT NULL, details jsonb NOT NULL);
                INSERT INTO requests(model,status,tokens,cost) VALUES('gpt-4o-mini','settled',3,100);
                INSERT INTO audit_events(action,target,details) VALUES('Created',7,'{}');
            """)
            for migration in migrations * 2:
                c.execute(migration.read_text())

        def legacy_db():
            c = db()
            c.execute("SET search_path=legacy")
            return c

        with patch("backend.services.reporting.db", legacy_db):
            result = self.client.get("/api/state")
            self.assertEqual(result.status_code, 200)
            state = result.json()
            self.assertEqual(len(state["history"]), 1)
            self.assertEqual(state["daily"][-1]["cost"], 100)
            self.assertEqual(state["audit"][0]["target"], "7")
            self.assertEqual(
                self.client.put(
                    "/api/preferences",
                    json={"quota": 100, "cents": 100, "threshold": 90},
                ).status_code,
                200,
            )
            self.assertEqual(self.client.get("/api/state").json()["audit"][0]["id"], 2)

    @patch("backend.services.catalog.httpx.get")
    @patch("backend.services.inference.httpx.post")
    def test_catalog_import(self, post, get):
        c = self.client
        url = "/api/providers/openai/models"
        self.assertEqual(TestClient(gateway.app).get(url).status_code, 401)
        get.assert_not_called()
        get.return_value = httpx.Response(
            200,
            request=httpx.Request("GET", "http://localhost"),
            json={
                "data": [
                    {"id": "openai/gpt-test", "pricing": {"input": 0.5, "output": 2}},
                    {
                        "id": "gpt-test2",
                        "owned_by": "openai",
                        "pricing": {"prompt": "0.000001", "completion": "0.000003"},
                    },
                    {"id": "bedrock/amazon.test"},
                    {"id": "openai/image", "supported_endpoints": ["images"]},
                    {"id": "openai/other/model"},
                ]
            },
        )
        items = c.get(url).json()
        self.assertEqual(
            items,
            [
                dict(model="gpt-test", input_rate=500, output_rate=2000),
                dict(model="gpt-test2", input_rate=1000, output_rate=3000),
            ],
        )
        self.assertEqual(
            c.post(url, json=[dict(items[0], model="amazon.test")]).status_code, 409
        )
        self.assertEqual(
            c.post(url, json=[dict(items[0], input_rate=0)]).status_code, 422
        )
        self.assertEqual(c.post(url, json=[items[0], items[0]]).status_code, 409)
        self.assertEqual(c.post(url, json=items).json(), {"added": 2})
        self.assertEqual(c.post(url, json=items).status_code, 409)
        team = c.post("/api/teams", json={"name": "Catalog team"}).json()["id"]
        member = c.post("/api/members", json={"team": team, "name": "Owner"}).json()[
            "id"
        ]
        key = c.post(
            "/api/keys",
            json=dict(member=member, model="gpt-test", quota=10000, cents=100),
        ).json()["key"]
        auth = {"Authorization": "Bearer " + key}
        self.assertEqual(c.get(url, headers=auth).status_code, 401)
        self.assertEqual(
            c.get("/v1/models", headers=auth).json()["data"][0]["id"], "gpt-test"
        )
        post.return_value = httpx.Response(
            200,
            request=httpx.Request("POST", "http://localhost"),
            json={
                "choices": [{"message": {"content": "ok"}}],
                "usage": {"prompt_tokens": 4, "completion_tokens": 2},
            },
        )
        result = c.post(
            "/v1/chat/completions",
            headers=auth,
            json={
                "model": "gpt-test",
                "messages": [{"role": "user", "content": "hello"}],
            },
        )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(post.call_args.kwargs["json"]["model"], "openai/gpt-test")
        self.assertEqual(c.get("/api/state").json()["history"][0]["cost"], 6000)
        get.side_effect = httpx.ConnectError("unavailable")
        self.assertEqual(c.get(url).status_code, 502)
        self.assertIn("gpt-test", c.get("/api/state").json()["models"])

    @patch("backend.services.providers.connections")
    @patch("backend.services.catalog.httpx.get")
    @patch("backend.services.inference.httpx.post")
    def test_provider_access(self, post, get, connections):
        c = self.client
        sync = "/api/providers/sync"
        url = "/api/providers/groq"
        connections.return_value = {"groq", "openai"}
        self.assertEqual(TestClient(gateway.app).post(sync).status_code, 401)
        connections.assert_not_called()
        self.assertEqual(c.post(sync).status_code, 200)

        def policy():
            return next(
                p
                for p in c.get("/api/state").json()["provider_access"]
                if p["provider"] == "groq"
            )

        self.assertFalse(policy()["enabled"])
        self.assertEqual(c.get(url + "/models").status_code, 403)
        get.assert_not_called()
        self.assertEqual(c.put(url, json={"enabled": True}).status_code, 200)
        c.post(sync)
        self.assertTrue(policy()["enabled"])
        get.return_value = httpx.Response(
            200,
            request=httpx.Request("GET", "http://localhost"),
            json={"data": [{"id": "groq/vendor/chat-test"}]},
        )
        model = "vendor/chat-test"
        self.assertEqual(
            c.post(
                url + "/models",
                json=[dict(model=model, input_rate=100, output_rate=200)],
            ).status_code,
            200,
        )
        team = c.post("/api/teams", json={"name": "Discovery"}).json()["id"]
        member = c.post("/api/members", json={"name": "Dev", "team": team}).json()["id"]
        data = dict(model=model, member=member, cents=100, quota=10000)
        key = c.post("/api/keys", json=data).json()["key"]
        headers = {"Authorization": "Bearer " + key}
        post.return_value = httpx.Response(
            200,
            request=httpx.Request("POST", "http://localhost"),
            json={
                "choices": [{"message": {"content": "ok"}}],
                "usage": {"prompt_tokens": 2, "completion_tokens": 1},
            },
        )

        def send():
            return c.post(
                "/v1/chat/completions",
                headers=headers,
                json={"model": model, "messages": [dict(role="user", content="Hi")]},
            )

        self.assertEqual(send().status_code, 200)
        self.assertEqual(post.call_args.kwargs["json"]["model"], "groq/" + model)
        c.put(url, json={"enabled": False})
        self.assertEqual(c.post("/api/keys", json=data).status_code, 403)
        self.assertEqual(c.get("/v1/models", headers=headers).status_code, 403)
        self.assertEqual(send().status_code, 403)
        post.assert_called_once()
        c.put(url, json={"enabled": True})
        connections.return_value = set()
        c.post(sync)
        self.assertFalse(policy()["connected"])
        connections.return_value = {"groq"}
        c.post(sync)
        self.assertFalse(policy()["enabled"])

    @patch("backend.services.providers.Path.read_text", return_value="sample")
    @patch("backend.services.providers.httpx.Client")
    def test_provider_discovery_privacy(self, client, read):
        from backend.services.providers import connections

        upstream = client.return_value.__enter__.return_value
        upstream.get.return_value.json.return_value = {
            "connections": [
                {"provider": "test-one", "apiKey": "private"},
                {"provider": "test-one", "name": "private"},
            ]
        }
        self.assertEqual(connections(), {"test-one"})
        upstream.get.assert_called_once_with("/api/providers")
