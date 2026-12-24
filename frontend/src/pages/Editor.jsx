import { useState } from "react";
import {
  title,
  note,
  btn,
  primary,
  input,
  check,
  select,
  panel,
  pairs,
  link,
  money,
} from "../components/ui";
import { owner } from "../services/format";
export default function Editor({
  id,
  i,
  keys,
  members,
  teams,
  defaults,
  preferences,
  providers,
  provider_access: access,
  catalog,
  run,
}) {
  const edit = id === "edit",
    [k] = useState(edit ? keys.find((x) => x.id === i) : null);
  const [member, setMember] = useState(k?.member || i || members[0]?.id);
  const [name, rename] = useState(k?.name || "");
  const [model, choose] = useState(
    k?.model ||
      catalog.find((m) =>
        access.some((a) => a.provider === m.provider && a.enabled),
      )?.model,
  );
  const [budget, cap] = useState((k?.budget / 1e7 || preferences.cents) / 100);
  const [quota, setQuota] = useState(k?.quota || preferences.quota);
  const [dynamic, setDynamic] = useState(k?.dynamic_mode ?? true);
  const [minimum, setMinimum] = useState(k?.min_output_tokens ?? 1);
  const [tools, enable] = useState(k?.allow_tools ?? true);
  const [limited, restrict] = useState(!!k?.max_tool_rounds);
  const [rounds, setRounds] = useState(k?.max_tool_rounds || 4);
  const [open, expand] = useState(false);
  const [settings, configure] = useState({ ...defaults, ...k?.settings });
  if (edit && !k?.active) return note("Active key unavailable");
  if (!member)
    return note(
      <>
        Start by creating{" "}
        {teams.length ? link("a user", "user") : link("a team", "team")}.
      </>,
    );
  if (!model)
    return note(link("Enable a provider and add models first", "providers"));
  const provider = catalog.find((m) => m.model === model).provider;
  const models = (p) =>
    catalog.filter((m) => m.provider === p).map((m) => m.model);
  function save() {
    const data = {
      name: name.trim() || null,
      model,
      cents: Math.round(Number(budget) * 100),
      quota: Number(quota),
      dynamic_mode: dynamic,
      min_output_tokens: dynamic
        ? Number(minimum)
        : (k?.min_output_tokens ?? 1),
      allow_tools: tools,
      max_tool_rounds: limited ? Number(rounds) : null,
      settings,
    };
    if (edit)
      run("keys/" + i, "PUT", { ...data, version: k.version }, "detail/" + i);
    else run("keys", "POST", { ...data, member });
  }
  return (
    <>
      {title(
        edit ? "Edit API key" : "Create API key",
        "Configure model access and lifetime usage limits.",
      )}
      <div className="split">
        <div className="stack">
          {panel(
            "Key details",
            <div className="halves">
              {input("Key name", name, "text", rename)}
              <label>
                Owner and team
                <select
                  value={member}
                  disabled={edit}
                  onChange={(e) => setMember(Number(e.target.value))}
                >
                  {members.map((m) => (
                    <option key={m.id} value={m.id}>
                      {owner(members, teams, m.id)}
                    </option>
                  ))}
                </select>
              </label>
            </div>,
          )}
          <section>
            <h2>Provider and model</h2>
            <p>Choose an OmniRoute provider.</p>
            <div className="halves mt">
              {Object.entries(providers).map(([p, label]) => {
                const enabled = access.find((a) => a.provider === p).enabled;
                const ready = enabled && models(p).length > 0;
                return (
                  <label className="tile" key={p}>
                    <input
                      type="radio"
                      name="provider"
                      disabled={!ready}
                      checked={p === provider}
                      onChange={() => choose(models(p)[0])}
                    />
                    <div>
                      <b>{label}</b>
                      <p>
                        {ready
                          ? "Enabled"
                          : enabled
                            ? link(
                                "Add models",
                                "importModels/" +
                                  Object.keys(providers).indexOf(p),
                              )
                            : link("Manage access", "providers")}
                      </p>
                    </div>
                  </label>
                );
              })}
            </div>
            <div className="mt">
              {select("Allowed model", models(provider), model, choose)}
            </div>
          </section>
          {panel(
            "Usage and permissions",
            <>
              <div className="halves">
                {input("Lifetime budget (USD)", budget, "number", cap)}
                {input("Token limit", quota, "number", setQuota)}
              </div>
              <div className="actions mt">
                {check("Dynamic mode", dynamic, setDynamic)}
              </div>
              <p>
                {dynamic
                  ? "Reduce the output limit to fit the remaining budget and quota. Responses may be cut short."
                  : "Reject requests that exceed the remaining budget or quota."}
              </p>
              {dynamic && (
                <div className="mt">
                  {input(
                    "Minimum output tokens when reducing",
                    minimum,
                    "number",
                    setMinimum,
                  )}
                  <small>Smaller client requests are never increased.</small>
                </div>
              )}
              <div className="actions mt">
                {check("Allow tool calling", tools, enable)}
                {tools && check("Limit tool rounds", limited, restrict)}
              </div>
              {tools &&
                limited &&
                input(
                  "Maximum rounds per user message",
                  rounds,
                  "number",
                  setRounds,
                )}
            </>,
          )}
          <section>
            {btn(
              (open ? "▾" : "▸") + " Advanced settings",
              () => expand(!open),
              "plain",
            )}
            {open && (
              <>
                <p>Leave optional limits blank to remove them.</p>
                <div className="grid mt">
                  {Object.entries(settings).map(([key, v]) => {
                    const label = key.replaceAll("_", " "),
                      set = (value) => configure({ ...settings, [key]: value });
                    if (
                      key === "bedrock_count_tokens" &&
                      provider !== "bedrock"
                    )
                      return null;
                    if (key === "reasoning_effort")
                      return (
                        <div key={key}>
                          {select(
                            "Reasoning effort",
                            [
                              "",
                              "none",
                              "minimal",
                              "low",
                              "medium",
                              "high",
                              "xhigh",
                            ],
                            v || "",
                            (s) => set(s || null),
                          )}
                          <small>
                            Leave blank for the provider default. Choose a
                            supported level to request reasoning.
                          </small>
                        </div>
                      );
                    if (key === "bedrock_count_tokens")
                      return (
                        <div key={key}>
                          {check("Bedrock CountTokens", v, set)}
                          <small>
                            Requires BEDROCK_COUNT_REGION and AWS access on the
                            gateway host.
                          </small>
                        </div>
                      );
                    return (
                      <div key={key}>
                        {typeof v === "boolean"
                          ? check(label, v, set)
                          : key === "tool_choice"
                            ? select(
                                label,
                                ["", "auto", "none", "required"],
                                v || "",
                                (s) => set(s || null),
                              )
                            : input(label, v, "number", (s) =>
                                set(s === "" ? null : Number(s)),
                              )}
                      </div>
                    );
                  })}
                </div>
              </>
            )}
          </section>
          <div className="actions">
            {btn("Cancel", "keys", "link")}
            {primary(edit ? "Save changes" : "Create API key", save)}
          </div>
        </div>
        {panel(
          "Key summary",
          <>
            {note(
              edit
                ? "Changes apply to new requests."
                : "The secret is shown only once.",
            )}
            {pairs({
              Name: name || "—",
              Owner: owner(members, teams, member),
              Provider: providers[provider],
              Model: model,
              Budget: money(budget),
              Tokens: quota,
              "Output mode": dynamic ? "Dynamic" : "Strict",
              "Tool rounds": tools
                ? limited
                  ? rounds
                  : "Unlimited"
                : "Disabled",
            })}
          </>,
        )}
      </div>
    </>
  );
}
