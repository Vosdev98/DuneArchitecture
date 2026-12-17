import { readdir } from 'node:fs/promises';
import type { Feature } from './feature.ts';

const FEATURES = new URL('../features/', import.meta.url);

/** Finds features by their entrypoint file. There is no list to maintain. */
export async function loadFeatures(): Promise<Map<string, Feature>> {
  const found = new Map<string, Feature>();
  for (const folder of await readdir(FEATURES, { withFileTypes: true })) {
    if (!folder.isDirectory()) continue;
    const module: unknown = await import(new URL(`${folder.name}/entrypoint.ts`, FEATURES).href);
    const feature = readFeature(module, folder.name);
    if (found.has(feature.name)) throw new Error(`two features are named ${feature.name}`);
    found.set(feature.name, feature);
  }
  return found;
}

function readFeature(module: unknown, folder: string): Feature {
  if (typeof module === 'object' && module !== null && 'default' in module && isFeature(module.default)) {
    return module.default;
  }
  throw new TypeError(`features/${folder}/entrypoint.ts must default-export a Feature`);
}

function isFeature(value: unknown): value is Feature {
  return (
    typeof value === 'object' &&
    value !== null &&
    'name' in value &&
    typeof value.name === 'string' &&
    'summary' in value &&
    typeof value.summary === 'string' &&
    'run' in value &&
    typeof value.run === 'function'
  );
}
