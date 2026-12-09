/** The picked element as HTML to carry out of the page: a copy, with links absolute and nothing executable. */

const DROP = "script, style, noscript, template, iframe, object, embed, link, meta";

export function snapshot(element: Element, baseUrl: string): string {
  const copy = element.cloneNode(true) as Element;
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
