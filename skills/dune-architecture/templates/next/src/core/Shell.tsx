import Link from 'next/link';
import type { ReactNode } from 'react';
import { featureLinks } from './registry';

export function Shell({ children }: { readonly children: ReactNode }) {
  return (
    <>
      <nav style={{ display: 'flex', gap: '1rem' }}>
        {featureLinks.length === 0 ? <p>No features yet.</p> : null}
        {featureLinks.map((link) => (
          <Link key={link.href} href={link.href}>
            {link.title}
          </Link>
        ))}
      </nav>
      <main>{children}</main>
    </>
  );
}
