import ModelPicker from "./ModelPicker";
import { useEffect } from "react";
import {
  title,
  note,
  primary,
  btn,
  panel,
  pairs,
  link,
  status,
  Table,
} from "../components/ui";
import { dollars } from "../services/format";

export default function Providers({
  id,
  i,
  catalog,
  run,
  discover,
  providers,
  provider_access: access,
}) {
  const names = Object.keys(providers);
  const selected = names[i];
  const policy = (p) => access.find((row) => row.provider === p);
  const state = (p) =>
    status(
      !policy(p).connected
        ? "Disconnected"
        : policy(p).enabled
          ? "Enabled"
          : "Disabled",
    );
  const sync = () => run("providers/sync", "POST");
  useEffect(() => {
    if (id === "providers") sync();
  }, [id]);
  const toggle = (p) =>
    policy(p).connected &&
    btn(
      policy(p).enabled ? "Disable" : "Enable",
      () => {
        if (
          policy(p).enabled &&
          !window.confirm(
            "Disable " +
              providers[p] +
              "? Existing keys for this provider will stop working.",
          )
        )
          return;
        run("providers/" + p, "PUT", { enabled: !policy(p).enabled });
      },
      policy(p).enabled ? "" : "primary",
    );
  const add = (p) =>
    policy(p)?.enabled &&
    link("Add models", "importModels/" + names.indexOf(p));
  if (id === "providers" || id === "connect")
    return (
      <>
        {title(
          "Providers",
          "New OmniRoute providers start disabled. Enabling a provider allows model imports and key access.",
          primary("Refresh providers", sync),
        )}
        <Table
          name="Providers"
          cols="Provider|Gateway access|Models|Access|Catalog"
          rows={names.map((p, j) => [
            link(providers[p], "provider/" + j),
            state(p),
            catalog.filter((m) => m.provider === p).length,
            toggle(p),
            add(p),
          ])}
          action={
            ["localhost", "127.0.0.1"].includes(location.hostname) ? (
              <a href="http://127.0.0.1:20128" target="_blank" rel="noreferrer">
                Open OmniRoute ↗
              </a>
            ) : (
              <small>Manage OmniRoute on the gateway host.</small>
            )
          }
        />
      </>
    );
  if (id === "importModels") {
    if (!policy(selected)?.enabled)
      return note(link("Enable a provider first", "providers"));
    return (
      <ModelPicker {...{ i, catalog, run, discover, providers, access }} />
    );
  }
  if (id === "model") {
    const m = catalog[i];
    return m ? (
      <>
        {title(m.model, providers[m.provider], state(m.provider))}
        {panel(
          "Standard text rates",
          pairs({
            "Input per million tokens": dollars(m.rates[0] * 1e6),
            "Output per million tokens": dollars(m.rates[1] * 1e6),
            "OmniRoute model": m.provider + "/" + m.model,
          }),
        )}
      </>
    ) : (
      note("Unknown model")
    );
  }
  const first = names.findIndex((p) => policy(p).enabled);
  if (id === "provider" && !selected) return note("Unknown provider");
  return (
    <>
      {title(
        id === "models" ? "Models" : providers[selected],
        "Supported gateway models",
        id === "provider" ? (
          <>
            {toggle(selected)}
            {add(selected)}
          </>
        ) : first < 0 ? (
          link("Enable providers", "providers")
        ) : (
          primary("Add models", "importModels/" + first)
        ),
      )}
      <Table
        name="Models"
        cols="Model ID|Provider|Gateway access"
        rows={catalog.flatMap((m, j) =>
          id === "models" || m.provider === selected
            ? [
                [
                  link(m.model, "model/" + j),
                  providers[m.provider],
                  state(m.provider),
                ],
              ]
            : [],
        )}
      />
    </>
  );
}
