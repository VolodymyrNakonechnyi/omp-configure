import type { HookAPI } from '@oh-my-pi/pi-coding-agent/extensibility/hooks';
import { checkPath, editedPaths } from '../policy.ts';

export default function protectPaths(pi: HookAPI): void {
  pi.on('tool_call', async (event, ctx) => {
    for (const file of editedPaths(event.toolName, event.input ?? {})) {
      const verdict = checkPath(ctx?.cwd ?? process.cwd(), file);
      if (verdict) return verdict;
    }
    return undefined;
  });
}
