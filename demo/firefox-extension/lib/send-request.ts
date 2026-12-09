/** The POST that sends an update, as data, so the browser and the tests send exactly the same thing. */

export function updateRequest(key: string, update: unknown): RequestInit {
  return {
    method: "POST",
    headers: {
      Authorization: `Bearer ${key}`,
      // The simulator reads the key from X-Publisher; civicpatch ignores it.
      "X-Publisher": key,
      "Content-Type": "application/cloudevents+json",
    },
    body: JSON.stringify(update),
  };
}
