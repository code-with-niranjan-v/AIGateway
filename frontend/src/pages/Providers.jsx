import ModelPicker from "./ModelPicker";
import { useState } from "react";
import {
  title,
  note,
  primary,
  check,
  panel,
  pairs,
  link,
  status,
  Table,
} from "../components/ui";
import { providers, dollars } from "../services/format";
export default function Providers({
  id,
  i,
  catalog,
  preferences,
  run,
  discover,
}) {
  const [enabled, toggle] = useState(preferences.bedrock);
  if (id === "importModels")
    return <ModelPicker {...{ i, catalog, run, discover }} />;
  const names = Object.keys(providers),
    p = names[i];
  const state = (p) =>
    status(p === "openai" || preferences.bedrock ? "Enabled" : "Inactive");
  const setup = (
    <a href="http://127.0.0.1:20128" target="_blank" rel="noreferrer">
      Open OmniRoute ↗
    </a>
  );
  if (id === "providers")
    return (
      <>
        {title(
          "Providers",
          "Gateway permissions · Verify credentials in OmniRoute.",
          primary("Connect provider", "connect"),
        )}
        <Table
          name="Providers"
          cols="Provider|Gateway access|Models"
          rows={names.map((p, j) => [
            link(providers[p], "provider/" + j),
            state(p),
            catalog.filter((m) => m.provider === p).length,
          ])}
          action={setup}
        />
      </>
    );
  if (id === "connect")
    return (
      <>
        {title("Connect provider")}
        {panel(
          "Amazon Bedrock",
          <div className="stack">
            {note(
              "Configure credentials and region in OmniRoute before enabling access. Disabling access blocks existing Bedrock keys.",
            )}
            {setup}
            {check("Allow Amazon Bedrock", enabled, toggle)}
            {primary("Save access", () =>
              run("providers/bedrock", "PUT", { enabled }, "providers"),
            )}
          </div>,
        )}
      </>
    );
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
  return (
    <>
      {title(
        id === "models" ? "Models" : providers[p],
        "Supported gateway models",
        <>
          {id === "provider" &&
            p === "bedrock" &&
            link("Manage access", "connect")}
          {primary("Add models", "importModels/" + i)}
        </>,
      )}
      <Table
        name="Models"
        cols="Model ID|Provider|Gateway access"
        rows={catalog
          .map((m, j) => [
            link(m.model, "model/" + j),
            providers[m.provider],
            state(m.provider),
          ])
          .filter((row) => id === "models" || row[1] === providers[p])}
      />
    </>
  );
}
