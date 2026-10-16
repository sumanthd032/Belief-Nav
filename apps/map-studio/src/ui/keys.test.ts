import { describe, expect, it } from "vitest";
import { actionFor } from "./keys";

const key = (k: string, target?: HTMLElement, mod = false) =>
  ({
    key: k,
    ctrlKey: mod,
    metaKey: false,
    altKey: false,
    target,
  }) as unknown as KeyboardEvent;

describe("keyboard keys", () => {
  it("maps the review keys", () => {
    expect(actionFor(key("a"))).toBe("accept");
    expect(actionFor(key("R"))).toBe("reject");
    expect(actionFor(key("n"))).toBe("next");
    expect(actionFor(key("g"))).toBe("toggleGraph");
    expect(actionFor(key("2"))).toBe("floor2");
  });
  it("ignores keys typed into fields and with modifiers", () => {
    expect(actionFor(key("a", document.createElement("input")))).toBeNull();
    expect(actionFor(key("a", undefined, true))).toBeNull();
  });
});
