# AI Gateway

Local prototype for administering provider access through self-hosted OmniRoute.
Run as a regular user on Linux with Bash, Python 3.12 with venv, Node.js 24 or 26 and npm.

```bash
./start
```

The first run downloads dependencies, including the pinned OmniRoute npm distribution,
builds React and starts OmniRoute and FastAPI. Linux defaults to bundled PostgreSQL 16.
The upstream source tree is not vendored. No separate checkout, Docker or Redis needed.
Use Ctrl+C to stop. Restart after editing the UI. Run from a short local path for
PostgreSQL Unix socket support. To use an existing empty PostgreSQL database instead,
export DATABASE_URL before starting. Tables are created automatically.

## Windows

Install **Python 3.12 x64** with the Python launcher and **Node.js 24 or 26**
with npm on Windows. Use a local checkout in your user folder. Double-click
`start.cmd` or run `.\start.cmd` in PowerShell. The launcher creates a
Windows virtual environment, installs dependencies and builds React.
Keep your existing PostgreSQL service running. The launcher uses localhost
on port 5432 as postgres and prompts for the password without echoing it.
It creates the aigateway database if missing and initializes tables on startup.
Ctrl+C stops the gateway and OmniRoute. PostgreSQL stays running.

To skip the prompt, optionally save the following in `.local/postgres.env`
after replacing the password. Keep this plaintext file private. Git ignores it.

```dotenv
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_USER=postgres
POSTGRES_DB=aigateway
POSTGRES_PASSWORD='replace me'
```

Environment variables override the file. A preconfigured DATABASE_URL takes
precedence and must point to an existing database. Data from previous bundled
instances stays in .local/db and is not migrated automatically.
Run tests with `.venv\Scripts\python.exe -m unittest -v` after startup.

## Access from other devices

Run `start.cmd` on Windows or `./start` on Linux. The launcher prints portal
and API URLs for localhost and active private IPv4 addresses, including private
VPN or virtual adapters. Choose the LAN address matching the client network.
Restart after an IP change. For example, if the host address is 192.168.1.50,

- Open `http://192.168.1.50:8000` in a browser and enter the admin token.
- Set the developer SDK base URL to `http://192.168.1.50:8000/v1` and use
  a developer key. Keep the admin token private.

HTTP sends tokens and prompts unencrypted. Use only on a trusted network.
Restrict inbound TCP 8000 to trusted clients. Do not forward it on your router
or open OmniRoute (20128) or PostgreSQL (5432). For shared or untrusted networks
use a TLS reverse proxy with the launcher in localhost-only mode.

If Windows blocks access on a trusted Private network, run this once in an
administrator PowerShell window on the host:

```powershell
New-NetFirewallRule -DisplayName "AI Gateway LAN" -Direction Inbound -Protocol TCP -LocalPort 8000 -RemoteAddress LocalSubnet -Profile Private -Action Allow
```

To start only on localhost in PowerShell, set `$env:GATEWAY_LOCAL_ONLY = "1"`
before running `.\start.cmd`. On Linux run `GATEWAY_LOCAL_ONLY=1 ./start`.

## First request

1. Open http://127.0.0.1:20128 and sign in using the password in
   `.local/router-password`. In Providers, add your OpenAI API key and enable
   the connection. Leave automatic routing, fallback and prompt transformations
   off for the governed models. The launcher creates an internal OmniRoute
   key automatically. Keep it private.
2. Open http://127.0.0.1:8000 and use the token in `.local/admin`.
   Create a team, a user and an API key. Choose gpt-4o-mini for the example.
   Save the developer key immediately. Only a hash and prefix are stored.
3. In Bash, run the following. A successful inference may incur OpenAI charges.

```bash
read -rsp "Developer key: " AI_KEY
curl http://127.0.0.1:8000/v1/chat/completions \
  -H "Authorization: Bearer $AI_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"gpt-4o-mini","messages":[{"role":"user","content":"Say hello"}],"max_tokens":32}'
unset AI_KEY
```

Refresh the dashboard to see usage. For SDKs use the base URL
`http://127.0.0.1:8000/v1`. GET /v1/models returns the single allowed model.
POST /v1/chat/completions accepts text messages, function calls, max_tokens
(initial default 512, initial maximum 4096) or max_completion_tokens, optional temperature and streaming.

## Admin console

The launcher installs both npm projects and builds the React console with Vite.
During development, run `npm --prefix frontend run dev` alongside the gateway.
Use port 8000 for inference. UI routes, pages, hooks, services and shared components
live in `frontend/src`. FastAPI routes in `backend/routes` call services in
`backend/services`. Models, idempotent SQL migrations and tests live under
`backend/models`, `backend/migrations` and `backend/tests`.

- Configure provider credentials in OmniRoute, then open **Providers**. Opening
  this page or selecting **Refresh providers** synchronizes the connection list.
  The backend uses the local OmniRoute management password in
  `.local/router-password`. Only provider IDs and access flags reach the browser.
  Multiple connections for the same provider share one gateway policy.
- New providers start disabled. Click **Enable**, then **Add models**. Disabling
  access blocks model imports, key assignment and new requests using existing
  keys. Removing all connections for a discovered provider disables it on the
  next successful sync. Reconnecting it requires enabling it again. OpenAI and
  Amazon Bedrock remain built-in entries with their existing access settings.
  Verify upstream credentials separately. A failed refresh keeps saved policies.
- Open a key to rotate or revoke it. Rotation immediately invalidates the old
  secret and preserves the budget, usage and owner. Save the replacement before
  leaving the page.
- **Settings** controls default budgets, quotas and the notification threshold.
  The bell lists keys at or above the threshold. **Request history** shows
  reservations and their settlement status. Requests denied before reservation
  are excluded. The console shows the latest 200 requests and 200 audit events.
  Select a timestamp or HTTP error in **Request history** to see the upstream
  status, diagnostic message and reservation outcome. Earlier rows cannot be
  backfilled. The gateway stores up to 600 characters of provider error text
  with best-effort filtering for credentials and echoed content. Treat diagnostics
  as sensitive. Request records remain in PostgreSQL until manually purged.
- Use the admin bearer token for `POST /api/keys/{id}/rotate?version={version}`,
  `POST /api/providers/sync`, `PUT /api/providers/{provider}` with `{"enabled":true}` and `PUT /api/preferences`
  with `cents`, `quota` and `threshold` (percent). Read console data with
  `GET /api/state`.

## Add provider models

1. Open **Models → Add models** or select a provider under **Providers** and
   click **Add models**. Choose an enabled provider.
2. Search by model ID and select individual rows or **Select all visible**.
   The portal reads the local OmniRoute `/v1/models` catalog using the internal
   router key. It skips explicitly incompatible endpoints and supports vendor/model IDs for discovered providers.
   Only add models that support text Chat Completions through your connection.
   A listing does not guarantee subscription or regional access.
3. Check the input and output rates in USD per million tokens. Enter missing
   values in increments of $0.001. These flat rates are used for budget checks
   and usage estimates. Review them against provider pricing before importing.
4. Click **Add selected models**. The models are stored in PostgreSQL and
   available when creating or editing a key. Existing keys retain their model.
   Each model ID can belong to only one provider. Refreshing discovery does
   not change stored prices or remove models.

Admin endpoints are `GET` and `POST /api/providers/{provider}/models`.
POST accepts an array of objects with `model`, `input_rate` and `output_rate`.
The API uses integer nano-USD per token (1000 equals $1 per million tokens).
The server rechecks discovery before importing the batch in one transaction.

## Edit API keys

In the gateway dashboard on port 8000, open **API keys** and click **Edit** on an active row to change the model, USD
budget, token limit and **Allow tool calling** setting. The owner, key secret and
accumulated usage stay unchanged. Limits must cover pending reservations and
past usage. Revoked keys cannot be edited. Tool calling defaults to enabled
for both new and existing keys when the gateway upgrades the database.

For API access, use the admin bearer token with GET /api/state and PUT
/api/keys/{id}. Send the current version along with model, cents, quota and
allow_tools. If an edit returns 409, refresh and check the latest values.

## Tool names

Clients may use any string as a function name, including names such as
`filesystem:read_file`, Unicode, spaces and names over 64 characters.
Keep names unique within a request. The gateway maps names outside the common
provider format to request-local aliases in tool definitions, forced choices
and conversation history. It restores original names in structured tool calls
for JSON and streaming clients. Prompt text and argument values are unchanged.

## Bedrock CountTokens and reasoning

For AWS token counting, grant the gateway host identity `bedrock:CountTokens`
on the supported model. Set the region to match the OmniRoute Bedrock
connection. Example for a configured AWS profile in PowerShell:

```powershell
$env:AWS_PROFILE = "your-profile"
$env:BEDROCK_COUNT_REGION = "us-east-1"
.\start.cmd
```

The gateway uses the boto3 credential chain separately from OmniRoute. Setting
the region opts the host into sending eligible Bedrock request content directly
to AWS for counting. In **API keys → Create or Edit → Advanced settings**, use
**Bedrock CountTokens** to opt a key out. Counting runs only when local
estimation would reduce or reject a request. It converts text, system messages,
tool definitions, calls and results to Converse format. Unsupported counts,
missing credentials, structured output requests and replayed reasoning use the
local estimate. OmniRoute transformations can change the final token total.
Inference still goes through OmniRoute and reported usage settles the charge.

For models that support reasoning, set **Reasoning effort** under Advanced
settings or send `reasoning_effort` in a Chat Completions request. A blank
setting keeps the provider default. Explicit client effort or a provider-specific
`thinking` object overrides the key default. Only use supported settings.
The gateway also accepts `include_reasoning` and `reasoning_format`.
Read provider-supplied text from `choices[0].message.reasoning_content` or
`choices[0].delta.reasoning_content` for streaming. Native fields are preserved.
Models may provide only a summary or no reasoning text. Reasoning can consume
output tokens. The gateway does not generate missing reasoning.

## Dynamic mode

In **API keys → Create API key** or **Edit**, use **Dynamic mode** under
**Usage and permissions**. New keys default to enabled. Existing keys remain
strict until edited. The admin API accepts `dynamic_mode` and
`min_output_tokens` (default 1). Omitting either field on edit preserves it.

The gateway reserves estimated input first, then caps the requested or default
output by both remaining tokens and affordable output tokens. It recalculates
for every request, including streaming and tool follow-ups. If the reduced
allowance falls below the minimum, the request returns HTTP 429. A smaller
client request is never increased. Strict mode requires the entire reservation.
Per-request input and output policy checks still apply before allocation.

The provider enforces the output cap. Check for `finish_reason: "length"`
before using partial text or tool arguments. The gateway settles reported usage
afterward. Input estimates and configured rates can differ from provider billing.

## Per-key settings

Open **Create API key** or **Edit key**. The following controls are also available
as a nested `settings` object on POST /api/keys and PUT /api/keys/{id}. Omitting
the entire object on edit preserves existing settings. Supplying an object
replaces it, with missing fields restored to the defaults below. Use GET /api/state
to read the stored settings and defaults. GET /v1/models returns the effective
settings in each model's capabilities for the authenticated key.

| Setting | Initial value |
| --- | --- |
| default_output_tokens | 512 |
| max_output_tokens | 4096 |
| max_input_tokens (conservative estimate) | Unlimited |
| max_messages | Unlimited |
| max_tools | 128 |
| max_parallel_calls per assistant message | 128 |
| max_message_chars, max_argument_chars | 100000 each |
| timeout_seconds (upstream network inactivity) | 120 |
| allow_streaming | true |
| temperature, top_p, frequency_penalty, presence_penalty, seed, tool_choice | Provider defaults |

Clear an optional limit or send null to remove that gateway cap. A default
output size is required for reservations. Request-specific generation options
override defaults within the configured limits. A parallel limit of one turns
off parallel calls upstream. Excess calls returned by the provider produce an
error and may incur charges. Existing lifetime quotas and budget checks apply.
Provider limits and the Chat Completions protocol still apply, including one
completion per request. Tool argument and message lengths apply to submitted
history. Changing the timeout does not set a timeout for your client.

## Tool round limits

Use **Edit key → Allow tool calling → Limit tool rounds**. Leave the limit
unchecked for unlimited gateway rounds (the default for existing and new keys).
For API updates, pass a positive integer as `max_tool_rounds`, or explicitly send
`null` to turn it off. Omitting the field preserves the current limit on edits.

One assistant message containing one or more tool calls counts as one round
since the latest user message in the submitted history. The gateway is stateless
and cannot count history omitted by the client. After N rounds the gateway sends
`tool_choice: "none"` to request a final answer on the next model request.
Your client must submit all tool results and make that follow-up request. For
example, five tool rounds plus a final answer require six model requests.
A fixed five-iteration loop can stop before the answer arrives. The gateway
cannot change a client or provider limit. Budget, token and model context limits
still apply. Keep a client timeout or repeated-call guard for runaway loops.

The example in [examples/tool_loop.py](examples/tool_loop.py) reads the key's
round setting and makes the follow-up request after the last tool result.
It uses only a local clock function. Set AI_GATEWAY_API_KEY in the environment
and run `.venv\Scripts\python.exe examples\tool_loop.py` on Windows.
Requests may cost money. Press Ctrl+C to interrupt an unlimited loop.

## Function calling

Use an enabled key and a model with function support in OmniRoute. The client
executes approved functions locally. The gateway validates and forwards tool
definitions, assistant calls and matching results, including parallel calls.
Validate arguments and check permissions before allowing any side effects.
Each model request is charged separately. Set `stream: true` for SSE tool-call
deltas. Accumulate argument fragments by tool index before parsing them.
The gateway asks OmniRoute for final usage and includes the usage chunk in the
client stream when `stream_options.include_usage` is true. Missing final usage
or an interrupted stream leaves the estimated reservation in place.

Use the Chat Completions endpoint. The Responses API is not implemented.
Legacy functions and function_call request options are translated to tools
and tool_choice. Responses use modern tool_calls. Unsupported fields return
HTTP 422 with the field path in error.param. Use a single completion (n=1).

Example with the OpenAI Python SDK installed in your client environment and a
developer key in AI_GATEWAY_API_KEY:

```python
import os
from datetime import datetime, timezone
from openai import OpenAI

client = OpenAI(base_url="http://127.0.0.1:8000/v1",
                api_key=os.environ["AI_GATEWAY_API_KEY"])
messages = [{"role": "user", "content": "What time is it in UTC?"}]
tools = [{"type": "function", "function": {
    "name": "utc_time", "description": "Read the current UTC time",
    "parameters": {"type": "object", "properties": {}, "additionalProperties": False}
}}]
reply = client.chat.completions.create(
    model="gpt-4o-mini", messages=messages, tools=tools, tool_choice="required",
    parallel_tool_calls=False
).choices[0].message
if not reply.tool_calls:
    raise RuntimeError("Expected a tool call")
messages.append({"role": "assistant", "content": reply.content,
                 "tool_calls": [c.model_dump(exclude_none=True) for c in reply.tool_calls]})
for call in reply.tool_calls:
    if call.function.name != "utc_time":
        raise ValueError("Unexpected function")
    messages.append({"role": "tool", "tool_call_id": call.id,
                     "content": datetime.now(timezone.utc).isoformat()})
print(client.chat.completions.create(
    model="gpt-4o-mini", messages=messages, tools=tools, tool_choice="none"
).choices[0].message.content)
```


## Scope and checks

- One local administrator. Users represent key owners. No user logins, shared
  team budgets or monthly resets.
- Lifetime limits per key. The gateway reserves a UTF-8 byte estimate plus message
  overhead and maximum output under a PostgreSQL row lock. A short prompt may
  need a lower max_tokens near the limit. Usage settles at the configured text
  rates stored in `gateway_models`. Verify rates before use. These are estimates, not a billing
  guarantee. Cached tokens are charged as normal input. Unexpected transformations
  or provider usage may exceed the estimate.
- Explicit upstream 4xx rejections except 408 release reservations. Timeouts,
  ambiguous failures and crashes can retain reservations in the totals. Manual
  reconciliation is required. Check OpenAI billing before adjusting limits.
- Keep OmniRoute local. Protect .local, which contains credentials, database
  files and router logs. Review upstream retention settings before using sensitive
  prompts. A 502 reporting upstream 401 can mean OpenAI is not connected.
- After first startup, run `.venv/bin/python -m unittest -v` to test with a
  temporary PostgreSQL database and simulated upstream responses.

### Chat logs

Open **Inference → Chat logs** with the admin token. Select a log number to compare
client messages and declared tool names with the assistant response and tool calls.
The page records new authenticated chat completions, including validation errors,
policy rejections, and partial streams. It excludes invalid credentials and does
not backfill earlier requests. Request history remains the billing record.

PostgreSQL stores up to 65,536 characters per side, including tool arguments and
results. Explicit reasoning fields and authentication headers are excluded.
Credential masking is best effort. Treat prompts, responses, database backups
and admin access as sensitive. Entries disappear after seven days and are deleted
on the next log write. Use HTTPS on shared networks.
