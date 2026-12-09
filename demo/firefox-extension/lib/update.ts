/** Builds an organization roster update (schema/update.v1.json, `$defs/OrganizationRoster`) from what the person confirmed. */
import type { UpdateRecord } from "./extract";

export const DATASCHEMA = "https://civicpatch.org/schemas/updates/v1.json";
export const ROSTER = "org.civicpatch.organization_roster";

export type Agent = { type: "bot"; model: string } | { type: "human" };

export interface OrganizationRoster {
  specversion: "1.0";
  id: string;
  source: string;
  type: typeof ROSTER;
  subject: string;
  time: string;
  dataschema: typeof DATASCHEMA;
  data: { organization_label: string; agent: Agent; records: UpdateRecord[] };
}

export interface RosterInput {
  source: string;
  subject: string;
  organizationLabel: string;
  records: UpdateRecord[];
  agent: Agent;
  /** When the person last checked the page: now, when they build the update. */
  time: Date;
}

/**
 * The roster, with an id that is a hash of its content: sending the same roster twice is a duplicate civicpatch
 * ignores, and any change makes a new id. `time` is left out of the hash, so re-reading an unchanged page repeats.
 */
export async function buildRoster(input: RosterInput): Promise<OrganizationRoster> {
  const data = { organization_label: input.organizationLabel.trim(), agent: input.agent, records: input.records };
  const content = JSON.stringify({ source: input.source, subject: input.subject, data });
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(content));
  const hex = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
  return {
    specversion: "1.0",
    id: `ext-${hex.slice(0, 32)}`,
    source: input.source,
    type: ROSTER,
    subject: input.subject,
    time: input.time.toISOString(),
    dataschema: DATASCHEMA,
    data,
  };
}
