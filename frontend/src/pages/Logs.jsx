import { useEffect, useState } from "react";
import { btn, check, link, search, status, title } from "../components/ui";

function useLogs(read, path) {
  const [result, set] = useState({});
  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => {
      read(path).then(
        (data) => active && set({ path, data }),
        (error) => active && set({ path, error: error.message }),
      );
    }, 180);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [read, path]);
  return result.path === path ? result : {};
}

function Detail({ row, readLogs, close }) {
  const { data, error } = useLogs(readLogs, "/" + row.id);
  return (
    <section className="log-detail">
      <div className="row">
        <h2>
          Log #{row.id} · {row.model}
        </h2>
        {btn("Close", close)}
      </div>
      <p>
        {row.owner} · {row.key_name} ·{" "}
        {new Date(row.created_at).toLocaleString()}
      </p>
      {error && <p role="alert">{error}</p>}
      {!data && !error && <p>Loading messages…</p>}
      {data && (
        <>
          <div className="actions">
            {status(row.failed ? "Failed" : "Completed")}
            {row.request_id &&
              link("Request #" + data.request_id, "request/" + data.request_id)}
            {data.upstream_status && (
              <span>Upstream HTTP {data.upstream_status}</span>
            )}
          </div>
          {row.failed && (
            <div className="request-error">
              <h3>Request error</h3>
              <p>{data.error_message || data.error}</p>
            </div>
          )}
          <div className="log-columns">
            <div>
              <h3>Client messages</h3>
              <pre>{data.client_messages}</pre>
            </div>
            <div>
              <h3>Provider response</h3>
              <pre>{data.provider_response || "No response recorded."}</pre>
            </div>
          </div>
        </>
      )}
    </section>
  );
}

export default function Logs({ readLogs, history }) {
  const [query, setQuery] = useState("");
  const [failed, setFailed] = useState(false);
  const [pages, setPages] = useState([]);
  const [selected, select] = useState(null);
  const [version, refresh] = useState(0);
  const params = new URLSearchParams({ q: query, failed, version });
  if (pages.length) params.set("before", pages.at(-1));
  const { data, error } = useLogs(readLogs, "?" + params);
  function reset() {
    setPages([]);
    select(null);
  }
  return (
    <>
      {title(
        "Chat logs",
        "Last 7 days · Message bodies are visible to administrators. Sensitive information may appear here.",
        btn("Refresh", () => {
          reset();
          refresh(version + 1);
        }),
      )}
      {selected && (
        <Detail
          key={selected.id}
          row={{
            ...selected,
            request_id: history.some((r) => r.id === selected.request_id)
              ? selected.request_id
              : null,
          }}
          readLogs={readLogs}
          close={() => select(null)}
        />
      )}
      <section className="list">
        <div className="row pad">
          {search(
            "Search by model, provider, user, key or request ID",
            (value) => {
              reset();
              setQuery(value);
            },
          )}
          {check("Errors only", failed, (value) => {
            reset();
            setFailed(value);
          })}
        </div>
        {error ? (
          <p className="pad" role="alert">
            {error}
          </p>
        ) : !data ? (
          <p className="pad">Loading logs…</p>
        ) : !data.items.length ? (
          <p className="pad">No matching chat logs.</p>
        ) : (
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {[
                    "Log",
                    "Time",
                    "User",
                    "API key",
                    "Provider",
                    "Model",
                    "Mode",
                    "Result",
                  ].map((label) => (
                    <th key={label}>{label}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.items.map((row) => (
                  <tr
                    key={row.id}
                    className={selected?.id === row.id ? "log-selected" : ""}
                  >
                    <td>
                      {btn(
                        "#" + row.id,
                        () => {
                          select(row);
                          window.scrollTo(0, 0);
                        },
                        "link",
                      )}
                    </td>
                    <td>{new Date(row.created_at).toLocaleString()}</td>
                    <td>{row.owner}</td>
                    <td>{row.key_name}</td>
                    <td>{row.provider || "—"}</td>
                    <td>{row.model}</td>
                    <td>{row.streamed ? "Stream" : "JSON"}</td>
                    <td>{status(row.failed ? "Failed" : "Completed")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="row pad">
          Page {pages.length + 1}
          <div className="actions">
            {!!pages.length &&
              btn("Newer", () => {
                select(null);
                setPages(pages.slice(0, -1));
              })}
            {data?.more &&
              btn("Older", () => {
                select(null);
                setPages([...pages, data.items.at(-1).id]);
              })}
          </div>
        </div>
      </section>
    </>
  );
}
