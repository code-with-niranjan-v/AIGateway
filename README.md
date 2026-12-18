# AI Gateway

Local prototype for administering access to OpenAI through self-hosted OmniRoute.
Run as a regular user on Linux with Bash, Python 3.12 with venv, Node 24 and npm.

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

Install **Python 3.12 x64** with the Python launcher and **Node.js 24**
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
POST /v1/chat/completions accepts plain text messages, max_tokens (default 512),
optional temperature and stream=false. Other options are rejected.

## Scope and checks

- One local administrator. Users represent key owners. No user logins, shared
  team budgets, monthly resets, streaming, tools or Bedrock yet.
- Lifetime limits per key. The gateway reserves a UTF-8 byte estimate plus message
  overhead and maximum output under a PostgreSQL row lock. A short prompt may
  need a lower max_tokens near the limit. Usage settles at the configured text
  rates in gateway.py. Verify rates before use. These are estimates, not a billing
  guarantee. Cached tokens are charged as normal input. Unexpected transformations
  or provider usage may exceed the estimate.
- Explicit upstream 4xx rejections except 408 release reservations. Timeouts,
  ambiguous failures and crashes can retain reservations in the totals. Manual
  reconciliation is required. Check OpenAI billing before adjusting limits.
- Keep both services local. Protect .local, which contains credentials, database
  files and router logs. Review upstream retention settings before using sensitive
  prompts. A 502 reporting upstream 401 can mean OpenAI is not connected.
- After first startup, run `.venv/bin/python -m unittest -v` to test with a
  temporary PostgreSQL database and simulated upstream responses.
