import { describe, expect, it } from "vitest";
import { searchFromAddress, searchFromOrganization } from "./places";

describe("searchFromAddress", () => {
  it("finds the place's name in common government addresses", () => {
    expect(searchFromAddress("https://www.seattle.gov/council/members")).toBe("seattle");
    expect(searchFromAddress("https://www.ci.mukilteo.wa.us/government")).toBe("mukilteo");
    expect(searchFromAddress("https://cityofyakima.com/council")).toBe("yakima");
    expect(searchFromAddress("https://www.king-county.gov/")).toBe("king county");
  });

  it("gives nothing for something that isn't an address", () => {
    expect(searchFromAddress("not a url")).toBe("");
  });
});

describe("searchFromOrganization", () => {
  it("drops the words for the body", () => {
    expect(searchFromOrganization("Yakima City Council")).toBe("Yakima");
  });
});
