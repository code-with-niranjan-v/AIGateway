import { Settings, readSettings } from "./Settings";
import React, { useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Layers,
  KeyRound,
  Users,
  Boxes,
  Plus,
  RefreshCw,
  LogOut,
  X,
  ArrowUpRight,
  Copy,
  Coins,
  Activity,
} from "lucide-react";
import "./app.css";

const number = (n) => n.toLocaleString("en-US");
const dollars = (n) =>
  "$" +
  (n / 1e9).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 6,
  });
function App() {
  const [token, auth] = useState("");
  const [state, set] = useState(null);
  const [modal, show] = useState("");
  const [secret, reveal] = useState("");
  const [error, warn] = useState("");
  const [busy, lock] = useState(false);
  const [team, select] = useState("");
  const [editing, edit] = useState(null);
  const [limited, setLimited] = useState(false);
  const [toolsEnabled, setToolsEnabled] = useState(true);
  function open(name, key = null) {
    setLimited(key?.max_tool_rounds != null);
    setToolsEnabled(key?.allow_tools ?? true);
    edit(key);
    warn("");
    show(name);
    reveal("");
    select("");
  }
  async function run(
    path = "",
    body = null,
    method = body ? "POST" : "DELETE",
  ) {
    lock(true);
    warn("");
    async function api(route, method = "GET") {
      const res = await fetch("/api/" + route, {
        method,
        headers: {
          Authorization: "Bearer " + token.trim(),
          "Content-Type": "application/json",
        },
        body: body && method !== "GET" ? JSON.stringify(body) : undefined,
      });
      const data = await res.json();
      if (!res.ok) throw Error(data.error?.message || "Check the form fields");
      return data;
    }
    try {
      if (path) {
        const data = await api(path, method);
        open(data.key ? "New API key" : "");
        if (data.key) reveal(data.key);
      }
      set(await api("state"));
    } catch (e) {
      warn(e.message);
    } finally {
      lock(false);
    }
  }
  const brand = (
    <strong>
      <Layers /> AI Gateway
    </strong>
  );
  const alert = error && <p role="alert">{error}</p>;
  if (!state)
    return (
      <form
        className="login"
        onSubmit={(e) => {
          e.preventDefault();
          run();
        }}
      >
        {brand}
        <h1>Admin sign in</h1>
        <p>
          Use the access token saved in <code>.local/admin</code> by the startup
          command.
        </p>
        <label>
          Admin token
          <input
            required
            type="password"
            value={token}
            onChange={(e) => auth(e.target.value)}
          />
        </label>
        {alert}
        <button disabled={busy}>
          Sign in <ArrowUpRight />
        </button>
      </form>
    );

  const { teams, members, keys, models } = state;
  const active = keys.filter((k) => k.active);
  const sum = (field) => keys.reduce((n, k) => n + k[field], 0);
  const teamName = (id) => teams.find((t) => t.id === id)?.name;
  const actions = ["Team", "User", "API key"];
  function submit(e) {
    e.preventDefault();
    const data = Object.fromEntries(new FormData(e.target));
    if (data.usd) {
      data.cents = Math.round(Number(data.usd) * 100);
      delete data.usd;
    }
    if (modal === "API key") {
      const settings = readSettings(e.target);
      for (const field of Object.keys(settings)) delete data[field];
      data.settings = settings;
      delete data.team;
      data.allow_tools = toolsEnabled;
      data.max_tool_rounds = !toolsEnabled
        ? (editing?.max_tool_rounds ?? null)
        : limited
          ? Number(data.max_tool_rounds)
          : null;
      if (editing)
        return run(
          "keys/" + editing.id,
          { ...data, version: editing.version },
          "PUT",
        );
    }
    run(["teams", "members", "keys"][actions.indexOf(modal)], data);
  }
  return (
    <>
      <header>
        <nav>
          {brand}
          <span>Admin console</span>
          <button className="light" onClick={() => location.reload()}>
            <LogOut /> Sign out
          </button>
        </nav>
      </header>
      <main>
        <section>
          <div>
            <small>WORKSPACE</small>
            <h1>Access overview</h1>
          </div>
          <aside>
            {actions.map((name, i) => (
              <button
                key={name}
                className={i === 2 ? "" : "light"}
                disabled={
                  (i === 1 && !teams.length) || (i === 2 && !members.length)
                }
                onClick={() => open(name)}
              >
                <Plus />
                {name}
              </button>
            ))}
          </aside>
        </section>
        {!modal && alert}
        <article>
          {[
            [Users, "Teams / users", teams.length + " / " + members.length],
            [KeyRound, "Active keys", active.length],
            [Activity, "Tokens", number(sum("used"))],
            [Coins, "Estimated spend", dollars(sum("spent"))],
          ].map(([Icon, label, value]) => (
            <div key={label}>
              <Icon />
              {label}
              <b>{value}</b>
            </div>
          ))}
        </article>
        <div className="panel">
          <section>
            <div>
              <h2>API keys</h2>
              <p>Use Edit key to change tool calling, model or limits.</p>
            </div>
            <button className="light" disabled={busy} onClick={() => run()}>
              <RefreshCw />
              Refresh
            </button>
          </section>
          {!keys.length ? (
            <center>
              <Boxes size={36} />
              <h2>Set up developer access</h2>
              <p>
                Create a team, add a user, then issue a key with a model and
                limits.
              </p>
              <button
                onClick={() =>
                  open(
                    !teams.length
                      ? "Team"
                      : !members.length
                        ? "User"
                        : "API key",
                  )
                }
              >
                <Plus /> Create{" "}
                {!teams.length ? "team" : !members.length ? "user" : "API key"}
              </button>
            </center>
          ) : (
            <table>
              <thead>
                <tr>
                  {[
                    "Manage",
                    "User / team",
                    "Key prefix",
                    "Model",
                    "Tokens",
                    "Spend / limit",
                    "Status",
                    "",
                  ].map((x) => (
                    <th key={x}>{x}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {keys.map((k) => {
                  const m = members.find((u) => u.id === k.member);
                  return (
                    <tr key={k.id}>
                      <td>
                        {k.active ? (
                          <button
                            className="light"
                            disabled={busy}
                            onClick={() => open("API key", k)}
                          >
                            Edit key
                          </button>
                        ) : (
                          "Revoked"
                        )}
                      </td>
                      <td>
                        {m.name}
                        <p>{teamName(m.team)}</p>
                      </td>
                      <td>
                        <code>{k.prefix}…</code>
                      </td>
                      <td>
                        {k.model}
                        <p>Tools {k.allow_tools ? "on" : "off"}</p>
                        {k.allow_tools && (
                          <p>Rounds: {k.max_tool_rounds ?? "Unlimited"}</p>
                        )}
                      </td>
                      <td>
                        {number(k.used)} / {number(k.quota)}
                        <progress value={k.used} max={k.quota} />
                      </td>
                      <td>
                        {dollars(k.spent)} / {dollars(k.budget)}
                      </td>
                      <td>
                        <em className={k.active ? "active" : ""}>
                          {k.active ? "Active" : "Revoked"}
                        </em>
                      </td>
                      <td>
                        {k.active && (
                          <aside>
                            <button
                              className="danger"
                              disabled={busy}
                              onClick={() =>
                                confirm("Revoke this key permanently?") &&
                                run("keys/" + k.id)
                              }
                            >
                              Revoke
                            </button>
                          </aside>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
        <footer>
          Base URL <code>{location.origin}/v1</code> · Lifetime limits include
          pending reservations.
        </footer>
      </main>
      {modal && (
        <div className="overlay">
          <form
            className={modal === "API key" ? "key-form" : ""}
            onSubmit={submit}
          >
            <section>
              <h2>
                {secret ? modal : editing ? "Edit API key" : "Create " + modal}
              </h2>
              <button
                type="button"
                aria-label="Close"
                className="light"
                disabled={busy}
                onClick={() => open("")}
              >
                <X />
              </button>
            </section>
            {secret ? (
              <>
                <p>Save this key now. It will only appear once.</p>
                <textarea
                  readOnly
                  value={secret}
                  onFocus={(e) => e.target.select()}
                />
                <button
                  type="button"
                  onClick={() => navigator.clipboard.writeText(secret)}
                >
                  <Copy />
                  Copy key
                </button>
              </>
            ) : (
              <>
                {!editing && modal !== "Team" && (
                  <label>
                    Team
                    <select
                      name="team"
                      required
                      value={team}
                      onChange={(e) => select(e.target.value)}
                    >
                      <option value="">Choose team</option>
                      {teams.map((t) => (
                        <option key={t.id} value={t.id}>
                          {t.name}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                {modal !== "API key" ? (
                  <label>
                    {modal} name
                    <input name="name" required maxLength={80} />
                  </label>
                ) : (
                  <>
                    {editing ? (
                      <p>
                        {editing.prefix}… · The secret and usage stay unchanged.
                      </p>
                    ) : (
                      <label>
                        User
                        <select name="member" required key={team}>
                          <option value="">Choose user</option>
                          {members
                            .filter((m) => String(m.team) === team)
                            .map((m) => (
                              <option key={m.id} value={m.id}>
                                {m.name}
                              </option>
                            ))}
                        </select>
                      </label>
                    )}
                    <label>
                      Allowed model
                      <select name="model" defaultValue={editing?.model}>
                        {models.map((m) => (
                          <option key={m}>{m}</option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Budget (USD)
                      <input
                        type="number"
                        name="usd"
                        min=".01"
                        step=".01"
                        defaultValue={editing ? editing.budget / 1e9 : 10}
                        required
                      />
                    </label>
                    <label>
                      Token limit
                      <input
                        type="number"
                        name="quota"
                        min="1"
                        defaultValue={editing?.quota ?? 100000}
                        required
                      />
                    </label>
                    <label className="tools">
                      <input
                        type="checkbox"
                        name="allow_tools"
                        checked={toolsEnabled}
                        onChange={(e) => setToolsEnabled(e.target.checked)}
                      />
                      Allow tool calling
                    </label>
                    <div hidden={!toolsEnabled}>
                      <label className="tools">
                        <input
                          type="checkbox"
                          checked={limited}
                          onChange={(e) => setLimited(e.target.checked)}
                        />
                        Limit tool rounds
                      </label>
                      {limited ? (
                        <label>
                          Maximum rounds per user message
                          <input
                            type="number"
                            min="1"
                            max="2147483647"
                            step="1"
                            disabled={!toolsEnabled}
                            required={toolsEnabled}
                            name="max_tool_rounds"
                            defaultValue={editing?.max_tool_rounds ?? 10}
                          />
                        </label>
                      ) : (
                        <p>
                          Unlimited rounds. Budget and token limits still apply.
                        </p>
                      )}
                    </div>
                    <Settings
                      values={{ ...state.defaults, ...editing?.settings }}
                    />
                  </>
                )}
                <button disabled={busy}>
                  {editing ? "Save changes" : "Create " + modal}
                </button>
              </>
            )}
            {alert}
          </form>
        </div>
      )}
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
