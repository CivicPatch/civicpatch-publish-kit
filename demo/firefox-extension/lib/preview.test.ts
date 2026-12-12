import { describe, expect, it } from "vitest";
import { previewDocument } from "./preview";

describe("previewDocument", () => {
  it("wraps the pick in a document whose policy runs no scripts", () => {
    const doc = previewDocument("<ul><li>Rob Saka</li></ul>", "https://www.seattle.gov/council/members");
    expect(doc).toContain("<body><ul><li>Rob Saka</li></ul></body>");
    expect(doc).toMatch(/Content-Security-Policy" content="default-src 'none';/);
    expect(doc).not.toContain("script-src");
  });

  it("can't be broken out of through the page address", () => {
    const doc = previewDocument("", 'https://x.example/"><script>alert(1)</script>');
    expect(doc).toContain('href="https://x.example/&quot;><script>');
    expect(doc).not.toContain('href="https://x.example/">');
  });
});
