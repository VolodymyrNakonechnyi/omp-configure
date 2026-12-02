import type { HookAPI } from '@oh-my-pi/pi-coding-agent/extensibility/hooks';
import { checkBash } from '../policy.ts';

export default function guardBash(pi: HookAPI): void {
  pi.on('tool_call', async (event, ctx) => {
    if (event.toolName !== 'bash') return undefined;
    return checkBash(String(event.input?.command ?? ''));
  });
}
