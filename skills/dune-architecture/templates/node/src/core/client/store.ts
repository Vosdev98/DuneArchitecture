import { mkdir, readFile, rename, writeFile } from 'node:fs/promises';

const DATA = new URL('../../../.data/', import.meta.url);

/** Returns the saved text, or null if it was never saved. Parse it into a real type before returning it further. */
export async function load(name: string): Promise<string | null> {
  try {
    return await readFile(new URL(`${name}.json`, DATA), 'utf8');
  } catch (error) {
    if (error instanceof Error && 'code' in error && error.code === 'ENOENT') return null;
    throw error;
  }
}

/** Replaces the saved value in one step, so a crash never leaves half a file. */
export async function save(name: string, value: object): Promise<void> {
  await mkdir(DATA, { recursive: true });
  const draft = new URL(`${name}.json.tmp`, DATA);
  await writeFile(draft, JSON.stringify(value, null, 2));
  await rename(draft, new URL(`${name}.json`, DATA));
}
