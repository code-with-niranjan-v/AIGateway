import { useState } from "react";
import { Search, Plus, Pencil, KeyRound } from "lucide-react";
import Metrics from "../components/Metrics";
import Table from "../components/Table";
import { dollars, count, status } from "../services/format";
export default function Keys({ data, open }) {
  const [query, search] = useState("");
  const [filter, select] = useState("");
  const [team, choose] = useState("");
  const keys = data.keys.filter(
    (k) =>
      (!filter || status(k) === filter) &&
      (!team || String(k.owner.team) === team) &&
      [k.name, k.owner.name, k.prefix, k.model]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  const next = !data.teams.length
    ? "team"
    : !data.members.length
      ? "user"
      : "API key";
  return (
    <>
      <div className="row">
        <div>
          <h1>API keys</h1>
          <p>Manage model access and lifetime limits for each key.</p>
        </div>
        <button onClick={() => open("Create " + next)}>
          <Plus />
          Create {next}
        </button>
      </div>
      <Metrics data={data} />
      <section>
        <div className="tools">
          <div className="search">
            <Search />
            <input
              type="search"
              aria-label="Search keys"
              placeholder="Search keys, users or models"
              value={query}
              onChange={(e) => search(e.target.value)}
            />
          </div>
          <select
            aria-label="Team filter"
            value={team}
            onChange={(e) => choose(e.target.value)}
          >
            <option value="">All teams</option>
            {data.teams.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </select>
          <select
            aria-label="Status filter"
            value={filter}
            onChange={(e) => select(e.target.value)}
          >
            <option value="">All statuses</option>
            {["Active", "Paused", "Revoked"].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </div>
        <Table
          columns={[
            "Key",
            "Owner",
            "Model",
            "Tokens",
            "Spend / limit",
            "Status",
            "",
          ]}
          empty={
            !keys.length &&
            (data.keys.length ? (
              "No keys match these filters."
            ) : (
              <>
                <KeyRound />
                <h2>No API keys yet</h2>
                <p>Create a team, add a user and issue your first key.</p>
              </>
            ))
          }
        >
          {keys.map((k) => (
            <tr key={k.id}>
              <td>
                <b>{k.name}</b>
                <small>{k.prefix}…</small>
              </td>
              <td>
                {k.owner.name}
                <small>{k.owner.teamName}</small>
              </td>
              <td>
                <code>{k.model}</code>
              </td>
              <td>
                {count(k.used)} / {count(k.quota)}
                <progress value={k.used} max={k.quota} />
              </td>
              <td>
                {dollars(k.spent)} / {dollars(k.budget)}
                <progress value={k.spent} max={k.budget} />
              </td>
              <td>
                <em className={status(k)}>{status(k)}</em>
              </td>
              <td>
                {k.active && (
                  <button
                    className="light"
                    onClick={() => open("Edit API key", k)}
                  >
                    <Pencil />
                    Edit
                  </button>
                )}
              </td>
            </tr>
          ))}
        </Table>
        <footer>
          {keys.length} of {data.keys.length} keys · Totals include pending
          reservations
        </footer>
      </section>
    </>
  );
}
