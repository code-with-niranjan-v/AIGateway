export default function Login({ busy, run, error, brand }) {
  return (
    <div className="login">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          run(null, e.target.token.value.trim());
        }}
      >
        {brand}
        <h1>Admin sign in</h1>
        <p>
          Use the token in <code>.local/admin</code> on the gateway host.
        </p>
        <label>
          Admin token
          <input autoFocus name="token" type="password" required />
        </label>
        {error && <p role="alert">{error}</p>}
        <button disabled={busy}>Sign in</button>
      </form>
    </div>
  );
}
