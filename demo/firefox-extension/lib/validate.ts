/** Checks an update against civicpatch's JSON Schema, the contract every publisher shares. Interprets, never evals (MV3 CSP). */
import { Validator, type OutputUnit } from "@cfworker/json-schema";
import schema from "../../../schema/update.v1.json";

const validator = new Validator(schema as object, "2020-12", false);

// The schema's top level is a oneOf of the update types, in this order; the type picks the branch to report on.
const BRANCH: Record<string, number> = { "org.civicpatch.organization_roster": 0, "org.civicpatch.people_changes": 1 };
// Keywords that only say a part below them failed; the part below says what.
const WRAPPERS = new Set(["$ref", "properties", "items", "prefixItems", "oneOf", "anyOf", "allOf", "additionalProperties"]);

/** Every problem found, as "where: what"; empty when the update passes. */
export function checkUpdate(update: unknown): string[] {
  const result = validator.validate(update);
  if (result.valid) return [];
  const type = typeof update === "object" && update !== null ? (update as { type?: unknown }).type : undefined;
  const branch = typeof type === "string" ? BRANCH[type] : undefined;
  if (branch === undefined) return ["type: must be org.civicpatch.organization_roster or org.civicpatch.people_changes"];
  const own = result.errors.filter((e: OutputUnit) => e.keywordLocation.startsWith(`#/oneOf/${branch}/`));
  const leaves = own.filter((e) => !WRAPPERS.has(e.keyword));
  return (leaves.length > 0 ? leaves : own).map((e) => `${e.instanceLocation.replace(/^#\/?/, "") || "update"}: ${e.error}`);
}
