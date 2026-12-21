import { useEffect, useState } from "react";
import { title, btn, search, note, link } from "../components/ui";

function parseRate(value) {
  const rate = Number(value) * 1000;
  return rate > 0 &&
    rate <= 100000000 &&
    Math.abs(rate - Math.round(rate)) < 1e-6
    ? Math.round(rate)
    : 0;
}

export default function ModelPicker({
  i,
  catalog,
  run,
  discover,
  providers,
  access,
}) {
  const provider = Object.keys(providers)[i];
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const [query, filter] = useState("");
  const [revision, refresh] = useState(0);
  useEffect(() => {
    let current = true;
    setRows(null);
    setError("");
    discover(provider)
      .then((list) => {
        if (current)
          setRows(
            list.map((m) => ({
              model: m.model,
              input: m.input_rate ? m.input_rate / 1000 : "",
              output: m.output_rate ? m.output_rate / 1000 : "",
              selected: false,
            })),
          );
      })
      .catch((e) => {
        if (current) setError(e.message);
      });
    return () => {
      current = false;
    };
  }, [provider, revision]);
  const existing = new Set(catalog.map((m) => m.model));
  const visible = (rows || []).filter((m) =>
    m.model.toLowerCase().includes(query.toLowerCase()),
  );
  const available = visible.filter((m) => !existing.has(m.model));
  const selected = rows?.filter((m) => m.selected) || [];
  const valid =
    selected.length > 0 &&
    selected.every((m) => parseRate(m.input) && parseRate(m.output));
  const all = available.length > 0 && available.every((m) => m.selected);
  function change(row, values) {
    setRows(rows.map((m) => (m === row ? { ...m, ...values } : m)));
  }
  function rate(row, field) {
    return (
      <input
        type="number"
        min="0.001"
        step="0.001"
        max="100000"
        aria-label={row.model + " " + field}
        value={row[field]}
        placeholder="Required"
        onChange={(e) =>
          change(row, { [field]: e.target.value, selected: true })
        }
      />
    );
  }
  function save() {
    run(
      "providers/" + provider + "/models",
      "POST",
      selected.map((m) => ({
        model: m.model,
        input_rate: parseRate(m.input),
        output_rate: parseRate(m.output),
      })),
      "models",
    );
  }
  return (
    <>
      {title(
        "Add models",
        "Choose chat models advertised by OmniRoute.",
        link("Back to models", "models"),
      )}
      <div className="stack">
        <section className="stack">
          <div className="row">
            <label>
              Provider
              <select
                value={i}
                onChange={(e) =>
                  (location.hash = "importModels/" + e.target.value)
                }
              >
                {Object.values(providers).map((name, j) => (
                  <option
                    key={name}
                    value={j}
                    disabled={
                      !access.find(
                        (a) => a.provider === Object.keys(providers)[j],
                      ).enabled
                    }
                  >
                    {name}
                  </option>
                ))}
              </select>
            </label>
            {search("Search model IDs", filter)}
            {btn("Refresh list", () => refresh(revision + 1))}
          </div>
          {note(
            "Review standard text rates in USD per million tokens. Enter missing rates to three decimal places. Your provider account must have access to the selected models.",
          )}
        </section>
        {error ? (
          note(error)
        ) : !rows ? (
          note("Loading models…")
        ) : !rows.length ? (
          note(
            "No chat models returned. Check the provider connection in OmniRoute.",
          )
        ) : (
          <section className="list">
            <div className="row pad">
              <h2>
                {providers[provider]} · {selected.length} selected
              </h2>
              <button className="primary" disabled={!valid} onClick={save}>
                Add selected models
              </button>
            </div>
            {selected.length > 0 &&
              !valid &&
              note(
                "Every selected model needs positive input and output rates in increments of $0.001.",
              )}
            <div className="scroll">
              <table className="picker">
                <thead>
                  <tr>
                    <th>
                      <label className="check">
                        <input
                          type="checkbox"
                          checked={all}
                          disabled={!available.length}
                          onChange={() =>
                            setRows(
                              rows.map((m) =>
                                available.includes(m)
                                  ? { ...m, selected: !all }
                                  : m,
                              ),
                            )
                          }
                        />
                        Select all visible
                      </label>
                    </th>
                    <th>Model ID</th>
                    <th>Input ($ / 1M)</th>
                    <th>Output ($ / 1M)</th>
                  </tr>
                </thead>
                <tbody>
                  {visible.map((row) => {
                    const saved = catalog.find((m) => m.model === row.model);
                    return (
                      <tr key={row.model}>
                        <td>
                          {saved ? (
                            "Already added"
                          ) : (
                            <input
                              type="checkbox"
                              aria-label={"Select " + row.model}
                              checked={row.selected}
                              onChange={() =>
                                change(row, { selected: !row.selected })
                              }
                            />
                          )}
                        </td>
                        <td>{row.model}</td>
                        <td>
                          {saved ? saved.rates[0] / 1000 : rate(row, "input")}
                        </td>
                        <td>
                          {saved ? saved.rates[1] / 1000 : rate(row, "output")}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {!visible.length && <p className="pad">No matching models</p>}
          </section>
        )}
      </div>
    </>
  );
}
