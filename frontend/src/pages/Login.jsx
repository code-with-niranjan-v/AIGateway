import { brand, note } from "../components/ui";
export default function Login({ login, error, pending }) {
  return (
    <>
      <header>{brand}</header>
      <div className="center">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            login(e.target.token.value);
          }}
        >
          <section className="stack">
            <h1>Admin sign in</h1>
            <p>Manage provider access and API keys for your organization.</p>
            <label>
              Admin token
              <input required type="password" name="token" />
            </label>
            <small>Find your token in the gateway’s .local/admin file.</small>
            <button className="primary" disabled={pending}>
              Sign in
            </button>
            {error && note(error)}
          </section>
        </form>
      </div>
    </>
  );
}
