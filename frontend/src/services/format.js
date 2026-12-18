export const count = (n) => n.toLocaleString("en-US");
export const dollars = (n) =>
  "$" +
  (n / 1e9).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 9,
  });
export const status = (k) =>
  !k.active ? "Revoked" : k.paused ? "Paused" : "Active";
export function enrich(data) {
  const teams = new Map(data.teams.map((t) => [t.id, t.name]));
  const members = new Map(
    data.members.map((m) => [m.id, { ...m, teamName: teams.get(m.team) }]),
  );
  return {
    ...data,
    members: [...members.values()],
    keys: data.keys.map((k) => ({ ...k, owner: members.get(k.member) })),
  };
}
