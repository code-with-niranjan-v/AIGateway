import { useState } from "react";
import {
  title,
  btn,
  note,
  primary,
  input,
  panel,
  pairs,
  link,
  search,
  Table,
} from "../components/ui";
import { dollars, keyName } from "../services/format";
export default function Reports({
  id,
  i,
  keys,
  history,
  audit,
  preferences,
  run,
}) {
  const [q, find] = useState(""),
    [prefs, set] = useState({
      cents: preferences.cents,
      quota: preferences.quota,
      threshold: preferences.threshold,
    });
  if (id === "settings") {
    const field = (label, k, scale = 1) =>
      input(label, prefs[k] / scale, "number", (v) =>
        set({ ...prefs, [k]: Math.round(Number(v) * scale) }),
      );
    return (
      <>
        {title("Settings", "Defaults apply to newly created keys.")}
        <div className="split">
          {panel(
            "Default key policy",
            <div className="stack">
              {field("Budget (USD)", "cents", 100)}
              {field("Token quota", "quota")}
              {field("Usage alert threshold (%)", "threshold")}
              {primary("Save settings", () =>
                run("preferences", "PUT", prefs, "overview"),
              )}
            </div>,
          )}
          {panel(
            "Gateway",
            <div className="stack">
              <code>{location.origin}/v1</code>
              {link("Manage provider access", "providers")}
            </div>,
          )}
        </div>
      </>
    );
  }
  if (id === "alerts") {
    const alerts = keys.filter(
      (k) =>
        k.active &&
        100 * Math.max(k.used / k.quota, k.spent / k.budget) >=
          preferences.threshold,
    );
    return (
      <>
        {title(
          "Notifications",
          "Keys at or above " +
            preferences.threshold +
            "% of budget or token quota.",
        )}
        <Table
          name="Usage alerts"
          cols="Key|Spend|Tokens"
          rows={alerts.map((k) => [
            link(keyName(k), "detail/" + k.id),
            dollars(k.spent),
            k.used,
          ])}
        />
      </>
    );
  }
  const log = ["audit", "event"].includes(id),
    items = log ? audit : history,
    detail = log ? "event" : "request";
  const time = (r) => new Date(r.created_at).toLocaleString();
  if (id === detail) {
    const r = items.find((r) => r.id === i);
    return r ? (
      <>
        {title(log ? r.action : "Request #" + i, time(r))}
        {!log && (r.error_message || r.status === "Rejected") && (
          <section className="request-error">
            <h2>
              Request error
              {r.upstream_status ? " · HTTP " + r.upstream_status : ""}
            </h2>
            <p>
              {r.error_message ||
                "No error message was recorded for this request."}
            </p>
            {r.status === "Rejected" && (
              <small>The reserved tokens and budget were released.</small>
            )}
            {r.status === "Reserved" && (
              <small>
                Usage is uncertain. The reservation was retained for review.
              </small>
            )}
          </section>
        )}
        {panel(
          "Details",
          pairs(
            log
              ? { Actor: "Admin", Target: r.target }
              : {
                  "Key ID": link(r.key_id, "detail/" + r.key_id),
                  Model: r.model,
                  Accounting: r.status,
                  Tokens: r.tokens,
                  Cost: dollars(r.cost),
                },
          ),
        )}
      </>
    ) : (
      note("Outside the latest 200 records")
    );
  }
  return (
    <>
      {title(
        log ? "Audit log" : "Request history",
        "Latest 200 records",
        btn("Refresh", () => run()),
      )}
      <Table
        name={log ? "Admin activity" : "Usage reservations"}
        tools={search("Filter records", find)}
        cols={
          log
            ? "Time|Action|Target ID or setting"
            : "Time|Key ID|Model|Tokens|Cost|Accounting|Error"
        }
        rows={items
          .filter((r) =>
            Object.values(r).join(" ").toLowerCase().includes(q.toLowerCase()),
          )
          .map((r) => [
            link(time(r), detail + "/" + r.id),
            ...(log
              ? [r.action, r.target]
              : [
                  r.key_id,
                  r.model,
                  r.tokens,
                  dollars(r.cost),
                  r.status,
                  r.upstream_status
                    ? link("HTTP " + r.upstream_status, detail + "/" + r.id)
                    : r.error_message
                      ? link("Details", detail + "/" + r.id)
                      : "—",
                ]),
          ])}
      />
    </>
  );
}
