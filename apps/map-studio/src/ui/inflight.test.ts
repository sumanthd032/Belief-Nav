import { describe, expect, it } from "vitest";
import { once } from "./inflight";

describe("once", () => {
  it("drops a second call while the first is in flight", async () => {
    const flag = { current: false };
    let release = () => {};
    let calls = 0;
    const slow = () =>
      new Promise<void>((resolve) => {
        calls += 1;
        release = resolve;
      });
    const first = once(flag, slow);
    expect(await once(flag, slow)).toBe(false);
    release();
    expect(await first).toBe(true);
    expect(calls).toBe(1);
    expect(await once(flag, async () => {})).toBe(true);
  });

  it("frees the flag when the task fails", async () => {
    const flag = { current: false };
    await expect(
      once(flag, () => Promise.reject(new Error("409"))),
    ).rejects.toThrow("409");
    expect(flag.current).toBe(false);
  });
});
