import Link from 'next/link';
import type { ReactNode } from 'react';
import { featureLinks } from './registry';

export function Shell({ children }: { readonly children: ReactNode }) {
  const links = featureLinks();
  return (
    <>
      <nav style={{ display: 'flex', gap: '1rem' }}>
        {links.length === 0 ? <p>No features yet.</p> : null}
        {links.map((link) => (
          <Link key={link.href} href={link.href}>
            {link.title}
          </Link>
        ))}
      </nav>
      <main>{children}</main>
    </>
  );
}
