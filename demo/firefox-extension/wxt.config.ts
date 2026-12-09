import { defineConfig } from "wxt";

export default defineConfig({
  // WXT builds Firefox as MV2 unless told otherwise; the decision is MV3 for every browser.
  manifestVersion: 3,
  manifest: {
    name: "civicpatch publisher (demo)",
    // storage: settings (local) and the current pick (session). activeTab + scripting: the picker goes into
    // the page only when the person clicks Pick officials, so no blanket access to every site.
    permissions: ["storage", "activeTab", "scripting"],
    // civicpatch's place search (lib/civicpatch.ts) and GitHub's sign-in pages (lib/github-signin.ts); Firefox
    // asks the person before granting either. api.github.com allows any origin, so it needs none.
    host_permissions: ["https://civicpatch.org/*", "https://github.com/login/*"],
    description: "Pick the officials on a council page and turn them into a civicpatch roster update.",
    browser_specific_settings: {
      gecko: { id: "publisher-demo@civicpatch.org" },
    },
  },
});
