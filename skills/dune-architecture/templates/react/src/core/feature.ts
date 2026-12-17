import type { ComponentType } from 'react';

/** Each features/<name>/entrypoint.tsx default-exports one of these. */
export interface Feature {
  readonly id: string;
  readonly title: string;
  readonly Component: ComponentType;
}
