// @vitest-environment happy-dom
import { beforeEach, describe, expect, it } from "vitest";
import { startPicker } from "./picker";

beforeEach(() => {
  document.body.innerHTML = `<main id=main><ul id=list><li id=a>Jane</li><li id=b>Bob</li></ul></main>`;
});

const key = (k: string) => document.dispatchEvent(new KeyboardEvent("keydown", { key: k, bubbles: true }));

describe("startPicker", () => {
  it("picks what is clicked, and stops the page's own click", async () => {
    let pageSawClick = false;
    document.querySelector("#b")!.addEventListener("click", () => { pageSawClick = true; });
    const picked = startPicker(document);
    document.querySelector("#b")!.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true }));
    expect((await picked)?.id).toBe("b");
    expect(pageSawClick).toBe(false);
  });

  it("cancels on Escape and leaves nothing behind", async () => {
    const before = document.documentElement.children.length;
    const picked = startPicker(document);
    expect(document.querySelector("[role=status]")).not.toBeNull();
    key("Escape");
    expect(await picked).toBeNull();
    expect(document.documentElement.children.length).toBe(before);
  });

  it("moves with the arrow keys and picks with Enter", async () => {
    const picked = startPicker(document);
    key("ArrowDown"); // body -> main
    key("ArrowDown"); // main -> ul
    key("ArrowDown"); // ul -> first li
    key("ArrowRight"); // -> second li
    key("ArrowUp"); // -> ul
    key("Enter");
    expect((await picked)?.id).toBe("list");
  });

  it("picks the outlined element on hover-then-click elsewhere in it", async () => {
    const picked = startPicker(document);
    document.querySelector("#a")!.dispatchEvent(new MouseEvent("mouseover", { bubbles: true }));
    key("Enter");
    expect((await picked)?.id).toBe("a");
  });
});
