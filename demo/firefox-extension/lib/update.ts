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
 * The roster, with an id that is a hash of its content and its time: each save is its own event, so a re-check
 * that finds nothing changed is still on record (the user, 2026-12-11), while the same event sent twice keeps
 * one id.
 */
export async function buildRoster(input: RosterInput): Promise<OrganizationRoster> {
  const data = { organization_label: input.organizationLabel.trim(), agent: input.agent, records: input.records };
  const time = input.time.toISOString();
  const content = JSON.stringify({ source: input.source, subject: input.subject, time, data });
  const digest = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(content));
  const hex = [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
  return {
    specversion: "1.0",
    id: `ext-${hex.slice(0, 32)}`,
    source: input.source,
    type: ROSTER,
    subject: input.subject,
    time,
    dataschema: DATASCHEMA,
    data,
  };
}
