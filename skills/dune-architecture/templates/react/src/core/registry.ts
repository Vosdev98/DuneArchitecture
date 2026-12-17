import type { Feature } from './feature';

const modules = import.meta.glob<{ default: Feature }>('../features/*/entrypoint.tsx', { eager: true });

/** Found by entrypoint file at build time. There is no list to maintain. */
export const features: readonly Feature[] = Object.values(modules).map((module) => module.default);
