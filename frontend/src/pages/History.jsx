import Table from "../components/Table";
import { count, dollars } from "../services/format";
export default function History({ data, route }) {
  const audit = route.id === "audit";
  const rows = audit ? data.events : data.requests;
  return (
    <>
      <h1>{route.title}</h1>
      <p>
        Latest 100 {audit ? "admin changes" : "forwarded requests"} · Local time
      </p>
      <section>
        <Table
          columns={
            audit
              ? ["Time", "Action", "Target", "Details"]
              : ["Time", "Key", "Model", "Tokens", "Cost", "Status"]
          }
          empty={!rows.length && "No activity recorded yet."}
        >
          {rows.map((r) => (
            <tr key={r.id}>
              <td>{new Date(r.at).toLocaleString()}</td>
              {audit ? (
                <>
                  <td>{r.action}</td>
                  <td>#{r.target}</td>
                  <td className="details">
                    {Object.entries(r.details).map(([k, v]) => (
                      <span key={k}>
                        {k === "cents" ? "budget" : k}:{" "}
                        {k === "cents" ? dollars(v * 1e7) : String(v)}
                      </span>
                    ))}
                  </td>
                </>
              ) : (
                <>
                  <td>
                    #{r.key_id} {data.keys.find((k) => k.id === r.key_id)?.name}
                  </td>
                  <td>{r.model}</td>
                  <td>{count(r.tokens)}</td>
                  <td>{dollars(r.cost)}</td>
                  <td>
                    <em className={r.status}>{r.status}</em>
                  </td>
                </>
              )}
            </tr>
          ))}
        </Table>
      </section>
    </>
  );
}
