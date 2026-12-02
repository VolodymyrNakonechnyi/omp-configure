import type { HookAPI } from '@oh-my-pi/pi-coding-agent/extensibility/hooks';
import {
  FORMATTABLE,
  NOT_FORMATTED,
  editedPaths,
  projectPath,
} from '../policy.ts';

export default function formatEdited(pi: HookAPI): void {
  pi.on('tool_result', async (event, ctx) => {
    if (event.isError) return undefined;
    const root = ctx?.cwd ?? process.cwd();
    const files = editedPaths(event.toolName, event.input ?? {})
      .map((file) => projectPath(root, file))
      .filter(
        (file) =>
          !file.startsWith('..') &&
          FORMATTABLE.test(file) &&
          !NOT_FORMATTED.test(file),
      );
    if (files.length) {
      await pi.exec(
        'pnpm',
        ['exec', 'prettier', '--log-level', 'warn', '--write', ...files],
        { cwd: root },
      );
    }
    return undefined;
  });
}
