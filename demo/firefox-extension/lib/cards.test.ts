import { describe, expect, it } from "vitest";
import { CARD_FIELDS, cardRows, EMPTY } from "./cards";

describe("cardRows", () => {
  it("lists every field under its update name, in order, with empty ones marked", () => {
    const rows = cardRows({
      name: "Rob Saka", label: "Councilmember, District 1", source_url: "https://www.seattle.gov/council",
      url: "https://www.seattle.gov/council/members/rob-saka", other_names: ["Robert Saka", "Bob"],
    });
    expect(rows.map((r) => r.field)).toEqual([...CARD_FIELDS]);
    expect(Object.fromEntries(rows.map((r) => [r.field, r.value]))).toEqual({
      label: "Councilmember, District 1", other_names: "Robert Saka, Bob", email: EMPTY, phone: EMPTY,
      url: "https://www.seattle.gov/council/members/rob-saka", image: EMPTY, start_date: EMPTY, end_date: EMPTY,
    });
  });

  it("marks an empty list of other names as empty", () => {
    const rows = cardRows({ name: "A", label: "B", source_url: "u", other_names: [] });
    expect(rows.find((r) => r.field === "other_names")!.value).toBe(EMPTY);
  });
});
