'use client';

import { useSyncExternalStore } from 'react';

const listeners = new Set<() => void>();

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  window.addEventListener('storage', listener);
  return () => {
    listeners.delete(listener);
    window.removeEventListener('storage', listener);
  };
}

/** The only writer of browser storage. Wrap this in a named command per value. */
export function writeValue(key: string, value: string): void {
  localStorage.setItem(key, value);
  listeners.forEach((listener) => listener());
}

/** Re-renders when the value changes, in this tab or another. No effect needed. */
export function useStoredValue(key: string): string | null {
  return useSyncExternalStore(subscribe, () => localStorage.getItem(key), () => null);
}
