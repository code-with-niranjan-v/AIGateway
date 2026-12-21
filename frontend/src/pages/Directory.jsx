import { useState } from "react";
import {
  title,
  note,
  btn,
  primary,
  panel,
  link,
  input,
  search,
  Table,
} from "../components/ui";
import { keyName } from "../services/format";
export default function Directory({ id, i, teams, members, keys, run }) {
  const [name, set] = useState(""),
    [team, assign] = useState(i || teams[0]?.id);
  const user = ["users", "user", "profile"].includes(id),
    items = user ? members : teams;
  const label = user ? "user" : "team",
    list = label + "s",
    detail = user ? "profile" : "engineering";
  const group = (m) => teams.find((t) => t.id === m.team)?.name;
  const users = (t) => members.filter((m) => m.team === t.id);
  const access = (item) =>
    keys.filter((k) =>
      user ? k.member === item.id : users(item).some((m) => m.id === k.member),
    );
  if (id === label) {
    if (user && !teams.length) return note(link("Create a team first", "team"));
    return (
      <>
        {title("Create " + label)}
        {panel(
          "Details",
          <div className="stack">
            {input("Name", name, "text", set)}
            {user && (
              <label>
                Team
                <select
                  value={team}
                  onChange={(e) => assign(Number(e.target.value))}
                >
                  {teams.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <div className="actions">
              {btn("Cancel", list)}
              {primary("Create " + label, () =>
                run(
                  user ? "members" : "teams",
                  "POST",
                  user ? { name, team } : { name },
                  list,
                ),
              )}
            </div>
          </div>,
        )}
      </>
    );
  }
  if (id === detail) {
    const item = items.find((m) => m.id === i);
    if (!item) return note("Record unavailable");
    return (
      <>
        {title(
          item.name,
          user ? group(item) : "Team details",
          primary(
            user ? "Create API key" : "Add user",
            user ? "create/" + i : "user/" + i,
          ),
        )}
        <div className="stack">
          {!user && (
            <Table
              name="Users"
              cols="Name"
              rows={users(item).map((m) => [link(m.name, "profile/" + m.id)])}
            />
          )}
          <Table
            name="API keys"
            cols="Name|Model|Status"
            rows={access(item).map((k) => [
              link(keyName(k), "detail/" + k.id),
              k.model,
              k.active ? "Active" : "Revoked",
            ])}
          />
        </div>
      </>
    );
  }
  return (
    <>
      {title(
        user ? "Users" : "Teams",
        "Manage access across your organization.",
        primary("Create " + label, label),
      )}
      <Table
        name={user ? "Users" : "Teams"}
        tools={search("Filter by name", set)}
        cols={user ? "Name|Team|API keys" : "Name|Users|API keys"}
        rows={items
          .filter((m) => m.name.toLowerCase().includes(name.toLowerCase()))
          .map((m) => [
            link(m.name, detail + "/" + m.id),
            user ? group(m) : users(m).length,
            access(m).length,
          ])}
      />
    </>
  );
}
