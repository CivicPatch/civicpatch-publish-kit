/** JSON and JSONL laid out for reading: indented, and split into tokens the page colours. */

export type TokenKind = "key" | "string" | "number" | "literal" | "punctuation" | "space";

export interface Token {
  kind: TokenKind;
  text: string;
}

/** Each line of a JSONL file indented on its own, with a blank line between them. A line that isn't JSON stays as it is. */
export function prettyJsonl(text: string): string {
  return text
    .split("\n")
    .filter((line) => line.trim() !== "")
    .map((line) => {
      try {
        return JSON.stringify(JSON.parse(line), null, 2);
      } catch {
        return line;
      }
    })
    .join("\n\n");
}

const TOKEN = /("(?:\\.|[^"\\])*")(\s*:)?|(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|\b(true|false|null)\b|([{}[\],:])|(\s+)/g;

/** `text` cut into tokens whose texts join back to `text` exactly; anything unexpected comes out as punctuation. */
export function jsonTokens(text: string): Token[] {
  const tokens: Token[] = [];
  let at = 0;
  for (const match of text.matchAll(TOKEN)) {
    if (match.index > at) tokens.push({ kind: "punctuation", text: text.slice(at, match.index) });
    const [whole, string, colon, number, literal, punctuation] = match;
    if (string !== undefined && colon !== undefined) tokens.push({ kind: "key", text: string }, { kind: "punctuation", text: colon });
    else if (string !== undefined) tokens.push({ kind: "string", text: string });
    else if (number !== undefined) tokens.push({ kind: "number", text: number });
    else if (literal !== undefined) tokens.push({ kind: "literal", text: literal });
    else if (punctuation !== undefined) tokens.push({ kind: "punctuation", text: punctuation });
    else tokens.push({ kind: "space", text: whole });
    at = match.index + whole.length;
  }
  if (at < text.length) tokens.push({ kind: "punctuation", text: text.slice(at) });
  return tokens;
}
