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
      gecko: {
        id: "publisher-demo@civicpatch.org",
        // Firefox shows this before install (Firefox 140+, hence the minimum). What leaves the browser: the
        // picked part of a page, to Anthropic and, as the update, to GitHub (websiteContent); the officials'
        // names and contacts read from it, and the feed contact typed in Settings (personallyIdentifyingInfo).
        // The GitHub sign-in token goes only to GitHub, which issued it, so it isn't declared.
        strict_min_version: "140.0",
        data_collection_permissions: { required: ["websiteContent", "personallyIdentifyingInfo"] },
      },
      // Firefox for Android shows the declaration from 142.
      gecko_android: { strict_min_version: "142.0" },
    },
  },
});
