import { providerNames } from "../services/format";
import { useCallback, useState, useRef } from "react";
import { api } from "../services/api";
export function useGateway() {
  const token = useRef(""),
    busy = useRef(false);
  const [state, set] = useState(null),
    [error, warn] = useState(""),
    [secret, reveal] = useState(null),
    [pending, wait] = useState(false);
  async function run(path, method, data, next) {
    if (busy.current) return;
    busy.current = true;
    wait(true);
    warn("");
    try {
      if (path) {
        const result = await api(token.current, path, method, data);
        if (result.key) {
          reveal(result);
          location.hash = "secret/" + result.id;
        } else if (next) location.hash = next;
      }
      const state = await api(token.current, "state");
      set({ ...state, providers: providerNames(state.provider_access) });
    } catch (e) {
      warn(e.message);
    } finally {
      busy.current = false;
      wait(false);
    }
  }
  return {
    state,
    error,
    secret,
    pending,
    run,
    readLogs: useCallback((suffix) => api(token.current, "logs" + suffix), []),
    discover: (provider) =>
      api(token.current, "providers/" + provider + "/models"),
    warn,
    reveal,
    login(value) {
      token.current = value.trim();
      run();
    },
  };
}
