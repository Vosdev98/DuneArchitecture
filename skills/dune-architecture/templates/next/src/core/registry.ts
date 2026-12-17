import { existsSync, readdirSync } from 'node:fs';
import { join } from 'node:path';

export interface FeatureLink {
  readonly href: string;
  readonly title: string;
}

const FEATURES = join(process.cwd(), 'src', 'features');

/** Found by entrypoint file. There is no list to maintain. */
export function featureLinks(): FeatureLink[] {
  return readdirSync(FEATURES, { withFileTypes: true })
    .filter((entry) => entry.isDirectory() && existsSync(join(FEATURES, entry.name, 'entrypoint.tsx')))
    .map((entry) => ({ href: `/${entry.name}`, title: titleOf(entry.name) }));
}

function titleOf(folder: string): string {
  const words = folder.replaceAll('-', ' ');
  return words.charAt(0).toUpperCase() + words.slice(1);
}
