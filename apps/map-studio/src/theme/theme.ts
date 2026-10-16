import { tokens, type ThemeName } from "./tokens";

/** Sets the colour roles of a theme as CSS variables (--md-<role>). */
export function applyTheme(
  name: ThemeName,
  root: HTMLElement = document.documentElement,
): void {
  for (const [role, value] of Object.entries(tokens.color[name])) {
    root.style.setProperty(`--md-${role}`, value);
  }
  root.dataset.theme = name;
}

export function preferredTheme(): ThemeName {
  return window.matchMedia?.("(prefers-color-scheme: dark)").matches
    ? "dark"
    : "light";
}

/** WCAG relative luminance contrast of two #rrggbb colours. */
export function contrast(a: string, b: string): number {
  const lum = (hex: string) => {
    const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
    const l = c.map((v) =>
      v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4,
    );
    return 0.2126 * l[0] + 0.7152 * l[1] + 0.0722 * l[2];
  };
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}
