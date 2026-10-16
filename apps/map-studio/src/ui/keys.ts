import { useEffect, useRef } from "react";

/** Keys of UX.md section 13: A accept, R reject, E edit, N next, G toggle
 * graph, 1 to 9 switch floors. Ignored while typing in a field. */
export type KeyAction =
  | "accept"
  | "reject"
  | "edit"
  | "next"
  | "toggleGraph"
  | "delete"
  | "undo"
  | `floor${number}`;

export function actionFor(e: KeyboardEvent): KeyAction | null {
  if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "z")
    return "undo";
  if (e.ctrlKey || e.metaKey || e.altKey) return null;
  const t = e.target as HTMLElement | null;
  if (
    t &&
    (t.tagName === "INPUT" ||
      t.tagName === "TEXTAREA" ||
      t.tagName === "SELECT")
  )
    return null;
  const k = e.key.toLowerCase();
  if (k === "delete" || k === "backspace") return "delete";
  if (k === "a") return "accept";
  if (k === "r") return "reject";
  if (k === "e") return "edit";
  if (k === "n") return "next";
  if (k === "g") return "toggleGraph";
  if (/^[1-9]$/.test(k)) return `floor${Number(k)}` as KeyAction;
  return null;
}

export function useKeys(handler: (a: KeyAction) => void): void {
  // The latest handler, so the listener is added once.
  const latest = useRef(handler);
  useEffect(() => {
    latest.current = handler;
  });
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      const a = actionFor(e);
      if (a) {
        e.preventDefault();
        latest.current(a);
      }
    };
    window.addEventListener("keydown", on);
    return () => window.removeEventListener("keydown", on);
  }, []);
}
