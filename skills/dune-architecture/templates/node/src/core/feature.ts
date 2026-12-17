/** Each features/<name>/entrypoint.ts default-exports one of these. */
export interface Feature {
  readonly name: string;
  readonly summary: string;
  run(args: readonly string[]): number | Promise<number>;
}
