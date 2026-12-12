/** The states civicpatch's place search can be narrowed to, by the code it takes (`?state=wa`). */
export const STATES = [
  ["al", "Alabama"], ["ak", "Alaska"], ["az", "Arizona"], ["ar", "Arkansas"], ["ca", "California"], ["co", "Colorado"],
  ["ct", "Connecticut"], ["de", "Delaware"], ["dc", "District of Columbia"], ["fl", "Florida"], ["ga", "Georgia"],
  ["hi", "Hawaii"], ["id", "Idaho"], ["il", "Illinois"], ["in", "Indiana"], ["ia", "Iowa"], ["ks", "Kansas"],
  ["ky", "Kentucky"], ["la", "Louisiana"], ["me", "Maine"], ["md", "Maryland"], ["ma", "Massachusetts"],
  ["mi", "Michigan"], ["mn", "Minnesota"], ["ms", "Mississippi"], ["mo", "Missouri"], ["mt", "Montana"],
  ["ne", "Nebraska"], ["nv", "Nevada"], ["nh", "New Hampshire"], ["nj", "New Jersey"], ["nm", "New Mexico"],
  ["ny", "New York"], ["nc", "North Carolina"], ["nd", "North Dakota"], ["oh", "Ohio"], ["ok", "Oklahoma"],
  ["or", "Oregon"], ["pa", "Pennsylvania"], ["ri", "Rhode Island"], ["sc", "South Carolina"], ["sd", "South Dakota"],
  ["tn", "Tennessee"], ["tx", "Texas"], ["ut", "Utah"], ["vt", "Vermont"], ["va", "Virginia"], ["wa", "Washington"],
  ["wv", "West Virginia"], ["wi", "Wisconsin"], ["wy", "Wyoming"],
] as const satisfies readonly (readonly [string, string])[];

export type StateCode = (typeof STATES)[number][0];

const CODES = new Set<string>(STATES.map(([code]) => code));

/** The state a place is in, from its OCD id ("…/state:wa/place:seattle/…"); null for one with no state part. */
export function stateOf(ocdid: string): StateCode | null {
  const code = /\/state:([a-z]{2})(\/|$)/.exec(ocdid)?.[1];
  return code !== undefined && CODES.has(code) ? (code as StateCode) : null;
}
