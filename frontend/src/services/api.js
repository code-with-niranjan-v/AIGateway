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
  let result;
  try {
    result = await response.json();
  } catch {
    throw Error(
      `Gateway returned HTTP ${response.status} for /api/${path.split("?")[0]}. Check the start.cmd terminal for server errors.`,
    );
  }
  if (!response.ok) throw Error(result.error?.message || "Request failed");
  return result;
}
