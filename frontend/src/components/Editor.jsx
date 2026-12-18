import { useEffect, useRef, useState } from "react";
import { X, Copy } from "lucide-react";
export default function Editor({
  modal: { type, key: k },
  data,
  run,
  open,
  busy,
  error,
}) {
  const dialog = useRef();
  const [team, setTeam] = useState(String(k?.owner?.team || k?.team || ""));
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    dialog.current.showModal();
  }, []);
  const edit = type === "Edit API key",
    issue = type === "Create API key",
    secret = type === "Save your API key";
  function submit(e) {
    e.preventDefault();
    if (busy || secret) return;
    const f = Object.fromEntries(new FormData(e.currentTarget));
    if (edit || issue) {
      const policy = {
        name: f.name,
        model: f.model,
        cents: Math.round(Number(f.usd) * 100),
        quota: Number(f.quota),
      };
      if (edit)
        run([
          "keys/" + k.id,
          "PUT",
          { ...policy, paused: f.status === "Paused", version: k.version },
        ]);
      else run(["keys", "POST", { ...policy, member: Number(f.member) }]);
    } else run([f.team ? "members" : "teams", "POST", f]);
  }
  function change(rotate) {
    if (
      confirm(
        rotate
          ? "Rotate this key? Its current secret will stop working immediately."
          : "Permanently revoke this key? This cannot be undone.",
      )
    ) {
      run([
        "keys/" + k.id + (rotate ? "/rotate" : "") + "?version=" + k.version,
        rotate ? "POST" : "DELETE",
      ]);
    }
  }
  return (
    <dialog
      ref={dialog}
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) open();
      }}
    >
      <form onSubmit={submit}>
        <div className="row">
          <h2>{type}</h2>
          <button
            disabled={busy}
            type="button"
            aria-label="Close"
            className="light"
            onClick={() => open()}
          >
            <X />
          </button>
        </div>
        {secret ? (
          <>
            <p>This secret is shown once. Save it before closing.</p>
            <textarea readOnly value={k} onFocus={(e) => e.target.select()} />
            <button
              type="button"
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(k);
                  setCopied(true);
                } catch {
                  dialog.current.querySelector("textarea").select();
                }
              }}
            >
              <Copy />
              {copied ? "Copied" : "Copy key"}
            </button>
          </>
        ) : (
          <>
            <fieldset disabled={busy}>
              {edit && (
                <p>
                  {k.owner.teamName} / {k.owner.name} · {k.prefix}…
                </p>
              )}
              <label>
                {edit || issue ? "Key name" : "Name"}
                <input
                  required
                  maxLength={80}
                  name="name"
                  defaultValue={k?.name}
                />
              </label>
              {(type === "Create user" || issue) && (
                <label>
                  Team
                  <select
                    required
                    name="team"
                    value={team}
                    onChange={(e) => setTeam(e.target.value)}
                  >
                    <option value="">Choose team</option>
                    {data.teams.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.name}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              {issue && (
                <label>
                  User
                  <select
                    required
                    name="member"
                    key={team}
                    defaultValue={k?.owner?.id || ""}
                  >
                    <option value="">Choose user</option>
                    {data.members
                      .filter((m) => String(m.team) === team)
                      .map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.name}
                        </option>
                      ))}
                  </select>
                </label>
              )}
              {(issue || edit) && (
                <>
                  <label>
                    Allowed model
                    <select name="model" defaultValue={k?.model}>
                      {data.models.map((m) => (
                        <option key={m}>{m}</option>
                      ))}
                    </select>
                  </label>
                  <div className="actions">
                    <label>
                      Budget (USD)
                      <input
                        type="number"
                        min=".01"
                        step=".01"
                        max="1000000"
                        required
                        name="usd"
                        defaultValue={edit ? k.budget / 1e9 : 10}
                      />
                    </label>
                    <label>
                      Token limit
                      <input
                        type="number"
                        min="1"
                        max="1000000000000"
                        required
                        name="quota"
                        defaultValue={edit ? k.quota : 100000}
                      />
                    </label>
                  </div>
                </>
              )}
              {edit && (
                <>
                  <label>
                    Status
                    <select
                      name="status"
                      defaultValue={k.paused ? "Paused" : "Active"}
                    >
                      <option>Active</option>
                      <option>Paused</option>
                    </select>
                  </label>
                  <p>Changing limits or rotating keeps all previous usage.</p>
                  <div className="actions">
                    <button
                      className="light"
                      type="button"
                      onClick={() => change(true)}
                    >
                      Rotate key
                    </button>
                    <button
                      className="danger"
                      type="button"
                      onClick={() => change(false)}
                    >
                      Revoke key
                    </button>
                  </div>
                </>
              )}
              <button className="save">{edit ? "Save changes" : type}</button>
            </fieldset>
          </>
        )}
        {error && <p role="alert">{error}</p>}
      </form>
    </dialog>
  );
}
