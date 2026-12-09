/** The picked element as HTML to carry out of the page: a copy, with links absolute and nothing executable. */

const DROP = "script, style, noscript, template, iframe, object, embed, link, meta";

/** The styles that hide an element, read from the live page; null where the document has no window (tests). */
export interface Shown {
  display: string;
  visibility: string;
  opacity: string;
}

/**
 * Whether the person can't see this element. Hidden text still reaches the LLM otherwise, and a page can use
 * it to plant officials or links the person never saw (security review 2026-12-08, E1). Tiny, off-screen or
 * same-colour text isn't caught: the review table, which shows every field, is the last check.
 */
export function isHidden(element: Element, style: Shown | null): boolean {
  if (element.hasAttribute("hidden") || element.getAttribute("aria-hidden") === "true") return true;
  const inline = element.getAttribute("style")?.replace(/\s/g, "").toLowerCase() ?? "";
  if (/display:none|visibility:hidden|visibility:collapse/.test(inline)) return true;
  if (style === null) return false;
  return style.display === "none" || style.visibility === "hidden" || style.visibility === "collapse" || style.opacity === "0";
}

export function snapshot(element: Element, baseUrl: string): string {
  const copy = element.cloneNode(true) as Element;
  // The copy has the same elements in the same order, so each live element's styles mark its copy.
  const view = element.ownerDocument.defaultView;
  const live = [element, ...element.querySelectorAll("*")];
  const copies = [copy, ...copy.querySelectorAll("*")];
  const hidden = copies.filter((_, i) => {
    const original = live[i]!;
    const style = view ? view.getComputedStyle(original) : null;
    return isHidden(original, style && { display: style.display, visibility: style.visibility, opacity: style.opacity });
  });
  for (const node of hidden) if (node !== copy) node.remove();
  for (const node of copy.querySelectorAll(DROP)) node.remove();
  const absolute = (value: string | null): string | null => {
    if (value === null || value.trim() === "" || value.startsWith("#")) return value;
    try {
      return new URL(value, baseUrl).href;
    } catch {
      return value;
    }
  };
  for (const node of [copy, ...copy.querySelectorAll("*")]) {
    for (const attribute of [...node.attributes]) {
      if (attribute.name.startsWith("on")) node.removeAttribute(attribute.name);
    }
    for (const name of ["href", "src"]) {
      const value = absolute(node.getAttribute(name));
      if (value !== null) node.setAttribute(name, value);
    }
    node.removeAttribute("srcset");
    // Sites fill link titles with menu labels ("Main Menu Mobile - …"): noise for the LLM.
    node.removeAttribute("title");
  }
  return copy.outerHTML;
}
