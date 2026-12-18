import { KeyRound, Coins, Activity, Users } from "lucide-react";
import { dollars, count, status } from "../services/format";
export default function Metrics({ data }) {
  const sum = (field) => data.keys.reduce((n, k) => n + k[field], 0);
  return (
    <div className="metrics">
      {[
        [
          KeyRound,
          "Active keys",
          data.keys.filter((k) => status(k) === "Active").length,
        ],
        [Users, "Users", data.members.length],
        [Activity, "Tokens used", count(sum("used"))],
        [Coins, "Estimated spend", dollars(sum("spent"))],
      ].map(([Icon, label, value]) => (
        <section key={label}>
          <span>
            <Icon />
            {label}
          </span>
          <strong>{value}</strong>
        </section>
      ))}
    </div>
  );
}
