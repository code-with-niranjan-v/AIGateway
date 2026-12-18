import { useState } from "react";
import { request } from "../services/api";
import { enrich } from "../services/format";

export function useGateway() {
  const [token, auth] = useState("");
  const [data, setData] = useState(null);
  const [modal, setModal] = useState(null);
  const [error, warn] = useState("");
  const [busy, lock] = useState(false);
  function open(type, key) {
    warn("");
    setModal(type ? { type, key } : null);
  }
  async function run(action, login = token) {
    lock(true);
    warn("");
    try {
      if (action) {
        const result = await request(login, ...action);
        open(result.key ? "Save your API key" : null, result.key);
      }
      try {
        setData(enrich(await request(login)));
        auth(login);
      } catch (e) {
        throw Error(
          action ? "Saved. Refresh to reload the latest data." : e.message,
        );
      }
    } catch (e) {
      warn(e.message);
    } finally {
      lock(false);
    }
  }
  return { data, modal, error, busy, open, run };
}
