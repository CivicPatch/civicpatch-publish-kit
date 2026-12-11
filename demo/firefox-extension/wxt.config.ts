import { defineConfig } from "wxt";

export default defineConfig({
  // WXT builds Firefox as MV2 unless told otherwise; the decision is MV3 for every browser.
  manifestVersion: 3,
  manifest: {
    name: "civicpatch publisher (demo)",
    // storage: settings and the feed's file list (local), the current pick (session). activeTab + scripting: the
    // picker goes into the page only when the person clicks Pick officials, so no blanket access to every site.
    // downloads: the feed is written into the downloads folder (lib/save-feed.ts).
    permissions: ["storage", "activeTab", "scripting", "downloads"],
    // civicpatch's place search (lib/civicpatch.ts); Firefox asks the person before granting it.
    host_permissions: ["https://civicpatch.org/*"],
    description: "Pick the officials on a council page and turn them into a civicpatch roster update.",
    browser_specific_settings: {
      gecko: {
        id: "publisher-demo@civicpatch.org",
        // Firefox shows this before install (Firefox 140+, hence the minimum). What leaves the browser: the
        // picked part of a page, with the officials' names and contacts in it, to Anthropic (websiteContent,
        // personallyIdentifyingInfo). The feed, contact included, is written only to the person's own disk.
        strict_min_version: "140.0",
        data_collection_permissions: { required: ["websiteContent", "personallyIdentifyingInfo"] },
      },
      // Firefox for Android shows the declaration from 142.
      gecko_android: { strict_min_version: "142.0" },
    },
  },
});
