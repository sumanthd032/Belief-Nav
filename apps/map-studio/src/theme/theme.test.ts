import { describe, expect, it } from "vitest";
import { contrast } from "./theme";
import { tokens } from "./tokens";

describe("theme tokens", () => {
  it.each(["light", "dark", "highContrast"] as const)(
    "%s text roles meet WCAG",
    (name) => {
      const c = tokens.color[name];
      const need = name === "highContrast" ? 7 : 4.5;
      expect(contrast(c.onSurface, c.surface)).toBeGreaterThanOrEqual(need);
      expect(contrast(c.onPrimary, c.primary)).toBeGreaterThanOrEqual(need);
      expect(contrast(c.onSurfaceVariant, c.surface)).toBeGreaterThanOrEqual(
        need,
      );
    },
  );
});
