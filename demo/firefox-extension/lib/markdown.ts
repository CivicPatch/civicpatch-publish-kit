/** Turns picked HTML into Markdown for the LLM. Tables stay HTML: Turndown's core drops them, and HTML keeps them whole. */
import TurndownService from "turndown";

export function toMarkdown(html: string): string {
  const turndown = new TurndownService({ headingStyle: "atx", codeBlockStyle: "fenced", bulletListMarker: "-" });
  turndown.keep(["table"]);
  turndown.remove(["script", "style", "noscript", "button", "form", "input", "select", "textarea"]);
  turndown.remove((node) => node.nodeName.toLowerCase() === "svg");
  return turndown.turndown(html).replace(/\n{3,}/g, "\n\n").trim();
}
