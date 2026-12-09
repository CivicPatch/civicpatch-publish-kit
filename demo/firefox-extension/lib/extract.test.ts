import { describe, expect, it } from "vitest";
import { toRecords, type Extraction } from "./extract";

const record = (over: Partial<Extraction["records"][number]> = {}): Extraction["records"][number] => ({
  name: "Jane Doe", label: "Council Member, District 3", email: null, phone: null, url: null, image: null,
  start_date: null, end_date: null, other_names: [], ...over,
});

describe("toRecords", () => {
  it("sets the page as the source and leaves out empty fields", () => {
    expect(toRecords({ organization_label: "X", records: [record({ email: "  " })] }, "https://city.example/council")).toEqual([
      { name: "Jane Doe", label: "Council Member, District 3", source_url: "https://city.example/council" },
    ]);
  });

  it("keeps only web links, so a page can't plant a javascript: link", () => {
    const [r] = toRecords({ organization_label: "X", records: [record({ url: "javascript:alert(1)", image: "https://city.example/p.jpg" })] }, "u");
    expect(r).not.toHaveProperty("url");
    expect(r!.image).toBe("https://city.example/p.jpg");
    expect(toRecords({ organization_label: "X", records: [record({ url: "data:text/html,x", image: "not a link" })] }, "u")[0]).not.toHaveProperty("image");
  });

  it("keeps full dates and drops partial or impossible ones", () => {
    const [r] = toRecords({ organization_label: "X", records: [record({ start_date: "2024-01-02", end_date: "2027" })] }, "u");
    expect(r).toMatchObject({ start_date: "2024-01-02" });
    expect(r).not.toHaveProperty("end_date");
    expect(toRecords({ organization_label: "X", records: [record({ end_date: "2027-13-45" })] }, "u")[0]).not.toHaveProperty("end_date");
  });

  it("drops records without a name or office, and other names equal to the name", () => {
    const out = toRecords({ organization_label: "X", records: [record({ name: " " }), record({ other_names: ["Jane Doe", " Janie "] })] }, "u");
    expect(out).toHaveLength(1);
    expect(out[0]?.other_names).toEqual(["Janie"]);
  });
});
