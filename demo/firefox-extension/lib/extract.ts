/** What Claude is asked for, and how its answer becomes records in civicpatch's update format. */
import { z } from "zod";

// Zod otherwise probes for `new Function`, which the extension's content security policy blocks (security
// review 2026-12-08, E6): harmless, but a policy violation in the console.
z.config({ jitless: true });
import type { Pick } from "./pick";

/** The shape Claude must answer in: the format's record fields, minus `source_url`, which the page supplies. */
export const Extraction = z.object({
  organization_label: z.string().describe("The organization's name as the page writes it, e.g. Seattle City Council."),
  records: z.array(
    z.object({
      name: z.string(),
      label: z.string(),
      email: z.string().nullable(),
      phone: z.string().nullable(),
      url: z.string().nullable(),
      image: z.string().nullable(),
      start_date: z.string().nullable(),
      end_date: z.string().nullable(),
      other_names: z.array(z.string()),
    }),
  ),
});
export type Extraction = z.infer<typeof Extraction>;

/** A record in the update format (schema/update.v1.json, `$defs/Record`), as the extension sends it. */
export interface UpdateRecord {
  name: string;
  label: string;
  source_url: string;
  email?: string;
  phone?: string;
  url?: string;
  image?: string;
  start_date?: string;
  end_date?: string;
  other_names?: string[];
}

// General on purpose: nothing about any one site, so it works on any council page.
export const SYSTEM_PROMPT = `You read part of a local government web page and list the elected officials it shows, for civicpatch's roster updates.

One record per person per office. Write everything the way the page writes it; never guess or fill in.
- name: the person's name.
- label: the office they hold, with any district, ward, position or title such as Council President or Pro Tem, all in one label, e.g. "Council Member, District 3". If the page gives two offices for one person, write two records.
- email, phone: official contact only, exactly as shown; null if the page doesn't show one.
- url: the person's own page on this site; null if none.
- image: the link to their photo; null if none.
- start_date, end_date: when their current term started and ends, as YYYY-MM-DD, only if the page states the date; a year or month alone is not enough, so null.
- other_names: other names the page says they go by; empty if none.
- organization_label: the body they serve on, as the page names it, e.g. "Yakima City Council".

List only people who hold office now. Leave out staff, clerks, candidates, former members, and people who are only mentioned.`;

export function userMessage(pick: Pick, markdown: string): string {
  return `The page: ${pick.title} (${pick.url})\n\nThe part the person picked, as Markdown:\n\n${markdown}`;
}

const DATE = /^\d{4}-\d{2}-\d{2}$/;

/** Claude's answer as update records: values trimmed, empty ones dropped, malformed dates dropped, the page as the source. */
export function toRecords(extraction: Extraction, sourceUrl: string): UpdateRecord[] {
  const text = (value: string | null): string | undefined => {
    const trimmed = value?.trim();
    return trimmed ? trimmed : undefined;
  };
  // Only web links: a `javascript:` or `data:` link would pass the schema (security review 2026-12-08, E1).
  const link = (value: string | null): string | undefined => {
    const trimmed = text(value);
    try {
      return trimmed && ["http:", "https:"].includes(new URL(trimmed).protocol) ? trimmed : undefined;
    } catch {
      return undefined;
    }
  };
  const date = (value: string | null): string | undefined => {
    const trimmed = text(value);
    return trimmed && DATE.test(trimmed) && !Number.isNaN(Date.parse(trimmed)) ? trimmed : undefined;
  };
  return extraction.records
    .map((r) => ({ name: text(r.name), label: text(r.label), r }))
    .filter((x): x is { name: string; label: string; r: Extraction["records"][number] } => !!x.name && !!x.label)
    .map(({ name, label, r }) => {
      const record: UpdateRecord = { name, label, source_url: sourceUrl };
      const optional = { email: text(r.email), phone: text(r.phone), url: link(r.url), image: link(r.image),
        start_date: date(r.start_date), end_date: date(r.end_date) };
      for (const [key, value] of Object.entries(optional)) if (value !== undefined) Object.assign(record, { [key]: value });
      const others = r.other_names.map((n) => n.trim()).filter((n) => n !== "" && n !== name);
      if (others.length > 0) record.other_names = others;
      return record;
    });
}
