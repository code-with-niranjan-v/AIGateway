export async function request(token, path = "state", method = "GET", body) {
  const response = await fetch("/api/" + path, {
    method,
    headers: {
      Authorization: "Bearer " + token,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok)
    throw new Error(
      data.error?.message || data.detail?.[0]?.msg || "Request failed",
    );
  return data;
}
