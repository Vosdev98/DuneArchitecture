import type { Metadata } from 'next';
import type { ReactNode } from 'react';
import { Shell } from '@/core/Shell';
import './globals.css';

export const metadata: Metadata = { title: '{{PROJECT}}' };

export default function RootLayout({ children }: { readonly children: ReactNode }) {
  return (
    <html lang="en">
      <body>
        <Shell>{children}</Shell>
      </body>
    </html>
  );
}
