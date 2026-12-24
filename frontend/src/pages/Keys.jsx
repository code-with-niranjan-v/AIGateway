import SpendChart from "../components/SpendChart";
import { useState } from "react";
import { RefreshCw } from "lucide-react";
import {
  title,
  note,
  btn,
  primary,
  select,
  panel,
  pairs,
  link,
  metrics,
  status,
  search,
  bar,
  Table,
  count,
} from "../components/ui";
import { owner, dollars, keyName } from "../services/format";
export default function Keys({
  id,
  i,
  keys,
  providers,
  members,
  teams,
  catalog,
  run,
  secret,
  daily,
}) {
  const [q, find] = useState(""),
    [filter, choose] = useState("All providers"),
    [copied, copy] = useState("Copy");
  const k = keys.find((x) => x.id === i);
  const vendor = (k) =>
    providers[catalog.find((m) => m.model === k.model).provider];
  const who = (k) => owner(members, teams, k.member);
  const info = k && {
    Name: keyName(k),
    Prefix: k.prefix + "…",
    Owner: who(k),
    Provider: vendor(k),
    Model: k.model,
    Spend: dollars(k.spent) + " / " + dollars(k.budget),
    Tokens: count(k.used) + " / " + count(k.quota),
    "Output mode": k.dynamic_mode
      ? "Dynamic · minimum " + k.min_output_tokens
      : "Strict",
    "Tool rounds": k.allow_tools
      ? k.max_tool_rounds || "Unlimited"
      : "Disabled",
  };
  if (id === "secret") {
    if (!secret || secret.id !== i)
      return note(
        "The secret is no longer available. Rotate the key if needed.",
      );
    return (
      <>
        {title("Save your API key")}
        <div className="split">
          <div className="stack">
            {panel(
              "Secret access key",
              <div className="stack">
                {note("Copy this secret now. It cannot be displayed again.")}
                <code>{secret.key}</code>
                {btn(copied, async () => {
                  try {
                    await navigator.clipboard.writeText(secret.key);
                    copy("Copied");
                  } catch {
                    copy("Select the secret to copy manually");
                  }
                })}
              </div>,
            )}
            {panel("API base URL", <code>{location.origin}/v1</code>)}
            {primary("Done", "keys")}
          </div>
          {info && panel("Key summary", pairs(info))}
        </div>
      </>
    );
  }
  if (!k && !["overview", "keys"].includes(id)) return note("Key unavailable");
  if (id === "detail")
    return (
      <>
        {title(
          keyName(k),
          "API key details",
          k.active ? (
            <>
              {btn("Rotate", "rotate/" + i)}
              {btn("Revoke", "revoke/" + i, "red")}
              {primary("Edit key", "edit/" + i)}
            </>
          ) : (
            status("Revoked")
          ),
        )}
        <div className="split">
          {panel("Key details", pairs(info))}
          {panel(
            "Advanced settings",
            pairs(
              Object.fromEntries(
                Object.entries(k.settings).map(([key, v]) => [
                  key.replaceAll("_", " "),
                  String(v ?? "—"),
                ]),
              ),
            ),
          )}
        </div>
      </>
    );
  const overview = id === "overview",
    rotate = id === "rotate";
  const sum = (field, list = keys) => list.reduce((a, b) => a + b[field], 0);
  const rows = overview
    ? [...keys].sort((a, b) => b.spent - a.spent).slice(0, 5)
    : keys.filter(
        (k) =>
          (filter === "All providers" || vendor(k) === filter) &&
          [keyName(k), k.prefix, k.model, who(k)]
            .join(" ")
            .toLowerCase()
            .includes(q.toLowerCase()),
      );
  return (
    <>
      {title(
        overview ? "Overview" : "API keys",
        "All teams · Lifetime usage",
        <>
          {btn(
            <>
              <RefreshCw size={16} />
              Refresh
            </>,
            () => run(),
          )}
          {primary("Create API key", "create")}
        </>,
      )}
      <div className="stack">
        {metrics(
          ["Active keys", keys.filter((k) => k.active).length],
          ["Teams", teams.length],
          ["Tokens used", count(sum("used"))],
          ["Estimated spend", dollars(sum("spent"))],
        )}
        {overview && (
          <div className="split">
            {panel("Daily spend · Last 30 days", <SpendChart daily={daily} />)}
            {panel(
              "Spend by current provider",
              <div className="stack">
                {Object.values(providers).map((p) => {
                  const cost = sum(
                    "spent",
                    keys.filter((k) => vendor(k) === p),
                  );
                  return (
                    <div key={p}>
                      <div className="row">
                        {p}
                        <b>{dollars(cost)}</b>
                      </div>
                      {bar((100 * cost) / Math.max(1, sum("spent")))}
                    </div>
                  );
                })}
                {link("View providers", "providers")}
              </div>,
            )}
          </div>
        )}
        <Table
          name={overview ? "Highest spending keys" : "API keys"}
          action={overview && link("View all keys", "keys")}
          tools={
            !overview && (
              <>
                {search("Search by name, owner or model", find)}
                {select(
                  "",
                  ["All providers", ...Object.values(providers)],
                  filter,
                  choose,
                )}
              </>
            )
          }
          cols="Key name|Owner|Provider|Model|Spend / limit|Status|Actions"
          rows={rows.map((k) => [
            link(keyName(k), "detail/" + k.id),
            who(k),
            vendor(k),
            k.model,
            <>
              {dollars(k.spent)} / {dollars(k.budget)}
              {bar((100 * k.spent) / k.budget)}
            </>,
            status(k.active ? "Active" : "Revoked"),
            k.active
              ? link("Edit", "edit/" + k.id)
              : link("View", "detail/" + k.id),
          ])}
        />
      </div>
      {(rotate || id === "revoke") && (
        <div className="overlay">
          <section role="dialog" className="stack">
            <h2>
              {rotate ? "Rotate" : "Revoke"} {keyName(k)}?
            </h2>
            {note("The current secret will stop working immediately.")}
            <div className="actions">
              {btn("Cancel", "detail/" + i)}
              {rotate
                ? primary("Rotate key", () =>
                    run("keys/" + i + "/rotate?version=" + k.version, "POST"),
                  )
                : btn(
                    "Revoke key",
                    () => run("keys/" + i, "DELETE", undefined, "keys"),
                    "red",
                  )}
            </div>
          </section>
        </div>
      )}
    </>
  );
}
