import { loadFeatures } from './core/registry.ts';

const [name, ...args] = process.argv.slice(2);
const features = await loadFeatures();
const chosen = name === undefined ? undefined : features.get(name);

if (chosen) {
  process.exitCode = await chosen.run(args);
} else {
  for (const feature of features.values()) console.log(`${feature.name}: ${feature.summary}`);
  process.exitCode = name === undefined ? 0 : 1;
}
