/** The curl command that sends an update, for people who'd rather send it themselves. The key stays out of it. */

/** Quoted for a POSIX shell: single quotes, with each inner ' closed, escaped and reopened. */
export function shellQuote(text: string): string {
  return `'${text.replace(/'/g, `'\\''`)}'`;
}

export function curlCommand(endpoint: string, update: unknown): string {
  return [
    `curl -sS -X POST ${shellQuote(endpoint)}`,
    `  -H "Authorization: Bearer $CIVICPATCH_API_KEY"`,
    `  -H 'Content-Type: application/cloudevents+json'`,
    `  --data-binary ${shellQuote(JSON.stringify(update))}`,
  ].join(" \\\n");
}
