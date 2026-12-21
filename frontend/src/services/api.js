export async function api(token, path, method = "GET", data) {
  const response = await fetch("/api/" + path, {
    method,
    headers: {
      Authorization: "Bearer " + token,
      "Content-Type": "application/json",
    },
    body: JSON.stringify(data),
    cache: "no-store",
  });
  const result = await response.json();
  if (!response.ok) throw Error(result.error?.message || "Request failed");
  return result;
}
