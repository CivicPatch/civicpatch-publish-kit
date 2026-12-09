/**
 * Lets the person pick one element on the page. Mouse: hover outlines, click picks. Keyboard: the outline
 * starts on the focused element (or body); arrow up/down move to the parent or first child, left/right to
 * siblings, Enter picks. Escape cancels. Resolves with the element, or null when cancelled.
 */

const Z = "2147483647";

/**
 * Only the person's own input counts: a page script can dispatch clicks and keys too, and would otherwise pick
 * for them (security review 2026-12-08, E2). Tests pass their own test, since their events are synthetic.
 */
export type RealEvent = (event: Event) => boolean;

export function startPicker(doc: Document, real: RealEvent = (event) => event.isTrusted): Promise<Element | null> {
  return new Promise((resolve) => {
    const outline = doc.createElement("div");
    Object.assign(outline.style, {
      position: "fixed", pointerEvents: "none", zIndex: Z, border: "3px solid #d03b16",
      background: "rgba(208, 59, 22, 0.12)", boxSizing: "border-box", borderRadius: "2px",
    });
    const banner = doc.createElement("div");
    banner.setAttribute("role", "status");
    banner.textContent = "Click the part of the page that lists the officials. Arrow keys move, Enter picks, Escape cancels.";
    Object.assign(banner.style, {
      position: "fixed", top: "0", left: "0", right: "0", zIndex: Z, padding: "0.6rem 1rem",
      font: "600 16px/1.4 system-ui, sans-serif", color: "#fff", background: "#1f2430", textAlign: "center",
    });
    doc.documentElement.append(outline, banner);

    let current: Element = doc.activeElement && doc.activeElement !== doc.body ? doc.activeElement : doc.body;

    const show = (element: Element): void => {
      current = element;
      const box = element.getBoundingClientRect();
      Object.assign(outline.style, {
        top: `${box.top}px`, left: `${box.left}px`, width: `${box.width}px`, height: `${box.height}px`,
      });
      element.scrollIntoView?.({ block: "nearest" });
    };
    const ours = (target: EventTarget | null): boolean => target === outline || target === banner;

    const onOver = (event: MouseEvent): void => {
      if (!real(event)) return;
      if (event.target instanceof Element && !ours(event.target)) show(event.target);
    };
    const onClick = (event: MouseEvent): void => {
      if (!real(event)) return;
      event.preventDefault();
      event.stopPropagation();
      finish(event.target instanceof Element && !ours(event.target) ? event.target : current);
    };
    const onKey = (event: KeyboardEvent): void => {
      if (!real(event)) return;
      const moves: Record<string, () => Element | null> = {
        ArrowUp: () => (current.parentElement && current !== doc.body ? current.parentElement : null),
        ArrowDown: () => current.firstElementChild,
        ArrowLeft: () => current.previousElementSibling,
        ArrowRight: () => current.nextElementSibling,
      };
      if (event.key === "Escape") return stop(event, () => finish(null));
      if (event.key === "Enter") return stop(event, () => finish(current));
      const move = moves[event.key];
      if (move) stop(event, () => { const next = move(); if (next && !ours(next)) show(next); });
    };
    const stop = (event: Event, then: () => void): void => {
      event.preventDefault();
      event.stopPropagation();
      then();
    };
    const finish = (picked: Element | null): void => {
      doc.removeEventListener("mouseover", onOver, true);
      doc.removeEventListener("click", onClick, true);
      doc.removeEventListener("keydown", onKey, true);
      outline.remove();
      banner.remove();
      resolve(picked);
    };

    doc.addEventListener("mouseover", onOver, true);
    doc.addEventListener("click", onClick, true);
    doc.addEventListener("keydown", onKey, true);
    show(current);
  });
}
