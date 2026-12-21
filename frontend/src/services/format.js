const labels = new Map(
  Object.entries({
    openai: "OpenAI",
    bedrock: "Amazon Bedrock",
    openrouter: "OpenRouter",
    anthropic: "Anthropic",
    gemini: "Gemini",
    groq: "Groq",
    deepseek: "DeepSeek",
  }),
);
export function providerNames(access) {
  return Object.fromEntries(
    access.map(({ provider }) => [provider, labels.get(provider) ?? provider]),
  );
}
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
