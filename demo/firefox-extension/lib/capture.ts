/**
 * The part of the page to screenshot for the review page's preview: the picked element's box, in CSS pixels
 * from the top left of the page (not the window), as Firefox's `tabs.captureTab` takes it.
 */

export interface Area {
  x: number;
  y: number;
  width: number;
  height: number;
}

/** Keeps a picked page body from making a screenshot too large to hold in session storage. */
export const MAX_HEIGHT = 3000;

/** The element's box (from getBoundingClientRect) plus how far the page is scrolled; null when it has no size. */
export function captureArea(
  box: { left: number; top: number; width: number; height: number },
  scroll: { x: number; y: number },
): Area | null {
  const width = Math.round(box.width);
  const height = Math.min(Math.round(box.height), MAX_HEIGHT);
  if (width < 1 || height < 1) return null;
  return { x: Math.max(0, Math.round(box.left + scroll.x)), y: Math.max(0, Math.round(box.top + scroll.y)), width, height };
}

/** An Area from a message, or null when it isn't one: messages are untyped. */
export function parseArea(raw: unknown): Area | null {
  if (typeof raw !== "object" || raw === null) return null;
  const { x, y, width, height } = raw as Record<string, unknown>;
  const whole = (n: unknown): n is number => typeof n === "number" && Number.isInteger(n) && n >= 0;
  if (!whole(x) || !whole(y) || !whole(width) || !whole(height)) return null;
  if (width < 1 || height < 1 || height > MAX_HEIGHT) return null;
  return { x, y, width, height };
}
