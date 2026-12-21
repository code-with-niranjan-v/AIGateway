export const providers = { openai: "OpenAI", bedrock: "Amazon Bedrock" };
export const keyName = (k) => k.name || k.prefix + "…";
export const dollars = (n) =>
  "$" +
  (n / 1e9).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 6,
  });
export const owner = (members, teams, id) => {
  const member = members.find((m) => m.id === id);
  return member
    ? member.name + " · " + teams.find((t) => t.id === member.team)?.name
    : "—";
};
