import React from "react";

const limits = [
  ["default_output_tokens", "Default output tokens"],
  ["max_output_tokens", "Maximum output tokens"],
  ["max_input_tokens", "Estimated input tokens"],
  ["max_messages", "Messages per request"],
  ["max_tools", "Tools per request"],
  ["max_parallel_calls", "Calls per assistant message"],
  ["max_message_chars", "Characters per message"],
  ["max_argument_chars", "Characters per tool argument string"],
  ["timeout_seconds", "Upstream timeout (seconds)"],
];
const generation = [
  ["temperature", "Temperature", 0, 2],
  ["top_p", "Top P", 0, 1],
  ["frequency_penalty", "Frequency penalty", -2, 2],
  ["presence_penalty", "Presence penalty", -2, 2],
  ["seed", "Seed", -2147483648, 2147483647],
];

export function readSettings(form) {
  const values = new FormData(form);
  const settings = {
    allow_streaming: values.has("allow_streaming"),
    tool_choice: values.get("tool_choice") || null,
  };
  for (const [name] of [...limits, ...generation]) {
    const value = values.get(name);
    settings[name] = value === "" ? null : Number(value);
  }
  return settings;
}

export function Settings({ values }) {
  function input([name, label, min = 1, max = 2147483647]) {
    const sampling = generation.some(([key]) => key === name);
    return (
      <label key={name}>
        {label}
        <input
          type="number"
          name={name}
          min={min}
          max={max}
          step={sampling && name !== "seed" ? "any" : 1}
          required={name === "default_output_tokens"}
          placeholder={sampling ? "Provider default" : "Unlimited"}
          defaultValue={values[name] ?? ""}
        />
      </label>
    );
  }
  return (
    <>
      <details>
        <summary>Request limits & streaming</summary>
        <p>
          Clear an optional limit to remove the gateway cap. The default output
          must fit within the maximum.
        </p>
        <label className="tools">
          <input
            type="checkbox"
            name="allow_streaming"
            defaultChecked={values.allow_streaming}
          />
          Allow streaming
        </label>
        <div className="settings-grid">{limits.map(input)}</div>
      </details>
      <details>
        <summary>Generation defaults</summary>
        <p>
          Used when a request omits the setting. Leave blank to use provider
          defaults.
        </p>
        <div className="settings-grid">
          {generation.map(input)}
          <label>
            Tool choice
            <select name="tool_choice" defaultValue={values.tool_choice ?? ""}>
              <option value="">Provider default</option>
              <option value="auto">Automatic</option>
              <option value="none">None</option>
              <option value="required">Required</option>
            </select>
          </label>
        </div>
      </details>
    </>
  );
}
