import { analyzeSource } from '../src/engine.ts';
import { parseSource } from '../src/tree.ts';

export const source = (path: string, code: string) => parseSource(path, code);
export const analyze = (path: string, code: string) =>
  analyzeSource(parseSource(path, code));
export const rules = (path: string, code: string) =>
  analyze(path, code).findings.map((f) => f.rule);
