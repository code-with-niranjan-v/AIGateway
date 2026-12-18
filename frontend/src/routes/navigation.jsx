import { KeyRound, Users, Activity, ShieldCheck } from "lucide-react";
import { useState, useEffect } from "react";
import Keys from "../pages/Keys";
import Directory from "../pages/Directory";
import History from "../pages/History";

export const routes = [
  { id: "keys", title: "API keys", icon: KeyRound, page: Keys },
  { id: "directory", title: "Teams & users", icon: Users, page: Directory },
  { id: "requests", title: "Request history", icon: Activity, page: History },
  { id: "audit", title: "Audit log", icon: ShieldCheck, page: History },
];
export function useRoute() {
  const current = () =>
    routes.find((r) => location.hash === "#/" + r.id) || routes[0];
  const [route, set] = useState(current);
  useEffect(() => {
    const change = () => set(current());
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  return route;
}
