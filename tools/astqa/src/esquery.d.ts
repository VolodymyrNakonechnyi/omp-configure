declare module 'esquery' {
  export interface Selector {
    type: string;
  }
  export interface Options {
    visitorKeys?: Record<string, readonly string[]>;
    fallback?: (node: unknown) => string[];
  }
  export function parse(selector: string): Selector;
  export function matches(
    node: unknown,
    selector: Selector,
    ancestry?: unknown[],
    options?: Options,
  ): boolean;
  export function match(
    ast: unknown,
    selector: Selector,
    options?: Options,
  ): unknown[];
  const esquery: {
    parse: typeof parse;
    matches: typeof matches;
    match: typeof match;
  };
  export default esquery;
}
