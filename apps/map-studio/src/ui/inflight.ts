/**
 * Runs `task` unless an earlier task through the same flag is still running,
 * so a second key press cannot send a second request before the first one
 * returns. Resolves to whether the task ran.
 */
export async function once(
  flag: { current: boolean },
  task: () => Promise<void>,
): Promise<boolean> {
  if (flag.current) return false;
  flag.current = true;
  try {
    await task();
    return true;
  } finally {
    flag.current = false;
  }
}
