import { describe, expect, it } from "vitest";
import { jsonTokens, prettyJsonl } from "./json-view";

describe("prettyJsonl", () => {
  it("indents each line and keeps a line that isn't JSON", () => {
    expect(prettyJsonl('{"a":1}\n{"b":[true]}\nnope\n')).toBe('{\n  "a": 1\n}\n\n{\n  "b": [\n    true\n  ]\n}\n\nnope');
  });
});

describe("jsonTokens", () => {
  it("tells keys from strings, numbers and literals, and joins back to the text", () => {
    const text = '{\n  "a": "x:y",\n  "b": -1.5e3,\n  "c": null\n}';
    const tokens = jsonTokens(text);
    expect(tokens.map((t) => t.text).join("")).toBe(text);
    expect(tokens.filter((t) => t.kind === "key").map((t) => t.text)).toEqual(['"a"', '"b"', '"c"']);
    expect(tokens.filter((t) => t.kind === "string").map((t) => t.text)).toEqual(['"x:y"']);
    expect(tokens.find((t) => t.kind === "number")?.text).toBe("-1.5e3");
    expect(tokens.find((t) => t.kind === "literal")?.text).toBe("null");
  });

  it("keeps escaped quotes inside a string", () => {
    expect(jsonTokens('"a\\"b"')).toEqual([{ kind: "string", text: '"a\\"b"' }]);
  });
});
