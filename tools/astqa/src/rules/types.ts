import type { Node, SourceFile } from '../tree.ts';
import type { Route } from '../routes.ts';

export type Severity = 'high' | 'medium' | 'low';

export interface Finding {
  rule: string;
  severity: Severity;
  cwe?: string;
  file: string;
  line: number;
  scope: string;
  message: string;
  fix: string;
  snippet: string;
}

export interface RuleContext {
  file: SourceFile;
  ancestors: () => readonly Node[];
  scope: () => string;
  report: (node: Node, message?: string) => void;
}

export interface Rule {
  id: string;
  severity: Severity;
  cwe?: string;
  description: string;
  fix: string;
  files?: RegExp;
  listeners?: (ctx: RuleContext) => Record<string, (node: Node) => void>;
  routes?: (route: Route, report: (message: string) => void) => void;
}
