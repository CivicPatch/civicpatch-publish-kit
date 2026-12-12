import { describe, expect, it } from "vitest";
import { stateOf } from "./states";
import { searchUrl, searchFromAddress, searchFromOrganization } from "./places";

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

describe("searchUrl", () => {
  it("searches by name nationwide, or within a state, listing more when there's no name", () => {
    expect(new URL(searchUrl("seattle")).search).toBe("?q=seattle&limit=8");
    expect(new URL(searchUrl("seattle", "wa")).search).toBe("?q=seattle&limit=8&state=wa");
    expect(new URL(searchUrl("", "wa")).search).toBe("?q=&limit=25&state=wa");
  });
});

describe("stateOf", () => {
  it("reads the state from a place's OCD id", () => {
    expect(stateOf("ocd-jurisdiction/country:us/state:wa/place:seattle/government")).toBe("wa");
    expect(stateOf("ocd-jurisdiction/country:us/district:dc/government")).toBe(null);
    expect(stateOf("ocd-jurisdiction/country:us/state:zz/place:x/government")).toBe(null);
  });
});
