const entrypoints = import.meta.glob('../features/*/entrypoint.tsx');

export interface FeatureLink {
  readonly href: string;
  readonly title: string;
}

/** Found by entrypoint file at build time. There is no list to maintain. */
export const featureLinks: readonly FeatureLink[] = Object.keys(entrypoints).map((key) => {
  const folder = key.replace(/^\.\.\/features\/|\/entrypoint\.tsx$/g, '');
  const words = folder.replaceAll('-', ' ');
  return { href: `/${folder}`, title: words.charAt(0).toUpperCase() + words.slice(1) };
});
