/** A feed and a roster shared by the feed and propose tests. */
import type { FeedSettings } from "../lib/feed";
import type { OrganizationRoster } from "../lib/update";

export const feed: FeedSettings = {
  folder: "creyton", publisherName: "City of Creyton", website: "https://creyton.example",
  contactName: "Ada Clerk", contactEmail: "clerk@creyton.example",
};

export const roster: OrganizationRoster = {
  specversion: "1.0", id: "ext-0123456789abcdef0123456789abcdef", source: "https://creyton.example",
  type: "org.civicpatch.organization_roster", subject: "ocd-jurisdiction/country:us/state:wa/place:creyton/government",
  time: "2026-12-07T18:30:00.000Z", dataschema: "https://civicpatch.org/schemas/updates/v1.json",
  data: { organization_label: "City Council", agent: { type: "bot", model: "claude-opus-5-5" }, records: [{ name: "Zoë Ñúñez", label: "Mayor", source_url: "u" }] },
};
