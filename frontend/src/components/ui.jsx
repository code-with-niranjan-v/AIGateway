import {
  Layers,
  Search,
  Info,
  CircleCheck,
  CirclePause,
  CircleX,
} from "lucide-react";
export const money = (n) => "$" + Number(n).toFixed(2);
export const go = (id) => (location.hash = id);
export const btn = (title, id, kind = "") => (
  <button
    className={kind}
    onClick={() => (typeof id === "function" ? id() : go(id))}
  >
    {title}
  </button>
);
export const primary = (label, id) => btn(label, id, "primary");
export const link = (label, id) => <a href={"#" + id}>{label}</a>;
export const count = (v) => Number(v).toLocaleString("en-US");
export const status = (t = "Connected") => {
  let bad = ["Revoked", "Denied", "Failed"].includes(t),
    off = [
      "Disabled",
      "Disconnected",
      "Paused",
      "Inactive",
      "Pending",
    ].includes(t),
    Icon = bad ? CircleX : off ? CirclePause : CircleCheck;
  return (
    <span className={"status " + (bad ? "bad" : off ? "gray" : "")}>
      <Icon size={17} />
      {t}
    </span>
  );
};
export const note = (s, ok = false) => (
  <div className={"notice " + (ok ? "success" : "")}>
    {ok ? <CircleCheck /> : <Info />}
    {s}
  </div>
);
export const pairs = (obj) =>
  Object.entries(obj).map(([k, v]) => (
    <div key={k} className="pair">
      <span>{k}</span>
      <b>{v}</b>
    </div>
  ));
export const metrics = (...items) => (
  <section className="metrics">
    {items.map(([k, v]) => (
      <div key={k}>
        {k}
        <b>{v}</b>
      </div>
    ))}
  </section>
);
export const input = (k, v, type = "text", set) => (
  <label>
    {k}
    <input
      type={type}
      value={v ?? ""}
      onChange={(e) => set?.(e.target.value)}
    />
  </label>
);
export const select = (k, opts, v, set) => (
  <label>
    {k}
    <select
      value={set ? v : undefined}
      defaultValue={set ? undefined : v}
      onChange={(e) => set?.(e.target.value)}
    >
      {opts.map((o) => (
        <option key={o}>{o}</option>
      ))}
    </select>
  </label>
);
export const check = (k, v = true, set) => (
  <label className="check">
    <input
      type="checkbox"
      checked={v}
      onChange={(e) => set?.(e.target.checked)}
    />
    {k}
  </label>
);
export const bar = (v, color) => (
  <div className="bar">
    <i style={{ width: Math.min(v, 100) + "%", background: color }} />
  </div>
);
export const panel = (title, body, action) => (
  <section>
    <div className="row">
      <h2>{title}</h2>
      {action}
    </div>
    <div className="mt">{body}</div>
  </section>
);
export const title = (h, sub, actions) => (
  <div className="row title">
    <div>
      <h1>{h}</h1>
      {sub && <p>{sub}</p>}
    </div>
    <div className="actions">{actions}</div>
  </div>
);
export const buttons = (cancel, label, next) => (
  <div className="actions">
    {btn("Cancel", cancel, "link")}
    {primary(label, next)}
  </div>
);
export const search = (ph, on) => (
  <div className="search">
    <Search size={18} />
    <input
      type="search"
      aria-label={ph}
      placeholder={ph}
      onChange={(e) => on?.(e.target.value)}
    />
  </div>
);
export const brand = (
  <div className="brand">
    <Layers size={31} />
    AI Gateway
  </div>
);
export function Table({ name, cols, rows, tools, action }) {
  return (
    <section className="list">
      <div className="pad stack">
        <div className="row">
          <h2>
            {name} <span className="gray">({rows.length})</span>
          </h2>
          <div className="actions">{action}</div>
        </div>
        {tools && <div className="row">{tools}</div>}
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              {cols.split("|").map((c) => (
                <th key={c}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, i) => (
              <tr key={i}>
                {row.map((cell, j) => (
                  <td key={j}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="row pad gray">
        {rows.length
          ? "Showing all " + rows.length + " results"
          : "No matching results"}
        <span>Page 1 of 1</span>
      </div>
    </section>
  );
}
