/** civicpatch.org's palettes key off `<html data-theme>`; the extension follows the system setting. */
export function followSystemTheme(doc: Document): void {
  const dark = doc.defaultView?.matchMedia("(prefers-color-scheme: dark)");
  const apply = () => (doc.documentElement.dataset.theme = dark?.matches ? "dark" : "light");
  apply();
  dark?.addEventListener("change", apply);
}
