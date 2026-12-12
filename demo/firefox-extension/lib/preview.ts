/**
 * The picked HTML as a document for the review page's preview frame. The frame is `sandbox`ed with nothing
 * allowed (no scripts, forms, popups or navigation of the extension, and an origin of its own), and this
 * document also forbids scripts by its own policy: page HTML must never run with the extension's access.
 * The snapshot has already dropped scripts and styles, so it shows as plain HTML, not as the site styled it.
 */

const escapeAttribute = (text: string): string => text.replace(/&/g, "&amp;").replace(/"/g, "&quot;");

export function previewDocument(html: string, pageUrl: string): string {
  return `<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src https: http:; style-src 'unsafe-inline'">
<meta name="referrer" content="no-referrer">
<base href="${escapeAttribute(pageUrl)}" target="_blank">
<style>body{font:15px/1.45 system-ui,sans-serif;margin:12px;color:#1f2430;background:#fff}img{max-width:160px;height:auto}</style>
</head><body>${html}</body></html>`;
}
