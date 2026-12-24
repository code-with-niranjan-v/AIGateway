import Logs from "../pages/Logs";
import { useState as use, useEffect } from "react";
import { ChevronRight, ChevronDown, Search, Bell } from "lucide-react";
import { brand, btn, link, go } from "../components/ui";
import { useGateway } from "../hooks/useGateway";
import Login from "../pages/Login";
import Keys from "../pages/Keys";
import Editor from "../pages/Editor";
import Directory from "../pages/Directory";
import Providers from "../pages/Providers";
import Reports from "../pages/Reports";
const screens = {
  overview: "Overview",
  keys: "API keys",
  create: "Create API key",
  secret: "API key created",
  detail: "Key details",
  edit: "Edit API key",
  rotate: "Rotate API key",
  revoke: "Revoke API key",
  users: "Users",
  user: "Create user",
  profile: "User details",
  teams: "Teams",
  team: "Create team",
  engineering: "Team details",
  providers: "Providers",
  connect: "Connect provider",
  provider: "Provider details",
  models: "Models",
  importModels: "Add models",
  model: "Model details",
  history: "Request history",
  logs: "Chat logs",
  request: "Request details",
  audit: "Audit log",
  event: "Event details",
  settings: "Settings",
  alerts: "Notifications",
};
const nav = [
  "overview",
  "Access management",
  "keys",
  "users",
  "teams",
  "Inference",
  "providers",
  "models",
  "history",
  "logs",
  "-",
  "audit",
  "settings",
];

const destinations = Object.entries(screens).filter(([k]) => nav.includes(k));
export default function App() {
  const gateway = useGateway();
  const { state, error, secret, pending, run, warn, reveal } = gateway;
  const get = () =>
    screens[location.hash.slice(1).split("/")[0]]
      ? location.hash.slice(1)
      : "overview";
  const [route, set] = use(get),
    [menu, toggle] = use(false);

  useEffect(() => {
    function move() {
      set(get());
      toggle(false);
      window.scrollTo(0, 0);
      if (!get().startsWith("secret/")) reveal(null);
    }
    window.addEventListener("hashchange", move);
    return () => window.removeEventListener("hashchange", move);
  }, []);
  if (!state) return <Login {...gateway} />;
  const [id, n] = route.split("/"),
    i = Number(n || 0);
  const active =
    Object.entries({
      keys: "create secret detail edit advanced rotate revoke",
      users: "user profile",
      teams: "team engineering",
      providers: "connect provider",
      models: "model importModels",
      history: "request",
      audit: "event",
    }).find(([k, v]) => v.split(" ").includes(id))?.[0] || id;
  const group = ["keys", "teams", "users"].includes(active)
    ? "Access management"
    : ["providers", "models", "history", "logs"].includes(active)
      ? "Inference"
      : "";

  const Page =
    id === "edit" || id === "create"
      ? Editor
      : active === "keys" || id === "overview"
        ? Keys
        : ["teams", "users"].includes(active)
          ? Directory
          : ["providers", "models"].includes(active)
            ? Providers
            : id === "logs"
              ? Logs
              : Reports;
  return (
    <>
      <header>
        {brand}
        <div className="sep" />
        {btn(
          <>
            Services <ChevronDown size={17} />
          </>,
          () => toggle(!menu),
          "plain",
        )}
        <div className="search">
          <Search size={18} />
          <input
            placeholder="Search services"
            list="pages"
            onChange={(e) => {
              let key = destinations
                .map(([k]) => k)
                .find((k) => screens[k] === e.target.value);
              if (key) {
                go(key);
                e.target.value = "";
              }
            }}
          />
          <datalist id="pages">
            {destinations
              .map(([, v]) => v)
              .map((v) => (
                <option key={v}>{v}</option>
              ))}
          </datalist>
        </div>
        <div className="grow" />
        {btn(<Bell size={21} />, "alerts", "plain")}
        <div className="sep" />
        {btn("Sign out", () => location.reload(), "plain")}
      </header>
      {menu && (
        <section
          style={{
            position: "absolute",
            zIndex: 8,
            right: 20,
            top: 56,
            width: 330,
            maxHeight: "80vh",
            overflow: "auto",
          }}
        >
          <h3>Services</h3>
          {destinations.map(([k, v]) => (
            <div className="sm" key={k}>
              {link(v, k)}
            </div>
          ))}
        </section>
      )}
      <div className="trail">
        {link("AI Gateway", "overview")}
        {group && (
          <>
            <ChevronRight size={16} />
            {link(group, active)}
          </>
        )}
        {active !== id && (
          <>
            <ChevronRight size={16} />
            {link(screens[active], active)}
          </>
        )}
        <ChevronRight size={16} />
        {screens[id]}
      </div>
      <div className="shell">
        <div className="side">
          <h3>AI Gateway</h3>
          {nav.map((k) =>
            k === "-" ? (
              <hr key={k} />
            ) : screens[k] ? (
              <a
                key={k}
                href={"#" + k}
                className={
                  (active === k ? "active " : "") +
                  (["overview", "settings", "audit"].includes(k) ? "" : "sub")
                }
              >
                {screens[k]}
              </a>
            ) : (
              <div key={k} className="group">
                {k}
                <ChevronDown size={17} />
              </div>
            ),
          )}
        </div>

        <main>
          {error && (
            <div className="toast" role="alert">
              {error} {btn("Dismiss", () => warn(""))}
            </div>
          )}
          <fieldset disabled={pending}>
            <Page
              key={route}
              {...{
                id,
                i,
                run,
                discover: gateway.discover,
                readLogs: gateway.readLogs,
                secret,
                ...state,
              }}
            />
          </fieldset>
        </main>
      </div>
    </>
  );
}
