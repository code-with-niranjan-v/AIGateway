import { Plus } from "lucide-react";
import Table from "../components/Table";
export default function Directory({ data, open }) {
  return (
    <>
      <div className="row">
        <h1>Teams & users</h1>
        <div className="actions">
          <button className="light" onClick={() => open("Create team")}>
            <Plus />
            Create team
          </button>
          <button
            disabled={!data.teams.length}
            onClick={() => open("Create user")}
          >
            <Plus />
            Create user
          </button>
        </div>
      </div>
      <section>
        <Table
          columns={["Team", "User", "Keys issued", ""]}
          empty={!data.teams.length && "Create a team to add users."}
        >
          {data.teams.map((t) => {
            const users = data.members.filter((m) => m.team === t.id);
            return users.length ? (
              users.map((m) => (
                <tr key={m.id}>
                  <td>{t.name}</td>
                  <td>{m.name}</td>
                  <td>{data.keys.filter((k) => k.member === m.id).length}</td>
                  <td>
                    <button
                      className="light"
                      onClick={() => open("Create API key", { owner: m })}
                    >
                      Issue key
                    </button>
                  </td>
                </tr>
              ))
            ) : (
              <tr key={t.id}>
                <td>{t.name}</td>
                <td>No users</td>
                <td>0</td>
                <td>
                  <button
                    className="light"
                    onClick={() => open("Create user", { team: t.id })}
                  >
                    Add user
                  </button>
                </td>
              </tr>
            );
          })}
        </Table>
      </section>
    </>
  );
}
