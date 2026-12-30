import { expect } from 'vitest';
import * as matchers from '@testing-library/jest-dom/matchers';

// Register DOM matchers (toBeInTheDocument, toBeEnabled, ...) explicitly so they
// are guaranteed to be available regardless of the jest-dom entrypoint resolution.
expect.extend(matchers);

// ---------------------------------------------------------------------------
// localStorage shim
// ---------------------------------------------------------------------------
// Recent jsdom releases no longer expose window.localStorage by default, which
// breaks the JWT persistence code paths under test. Install a spec-compatible
// in-memory implementation when the environment does not provide one.
type StorageLike = {
  length: number;
  clear(): void;
  getItem(key: string): string | null;
  key(index: number): string | null;
  removeItem(key: string): void;
  setItem(key: string, value: string): void;
};

function createMemoryStorage(): StorageLike {
  const store = new Map<string, string>();
  return {
    get length(): number {
      return store.size;
    },
    clear(): void {
      store.clear();
    },
    getItem(key: string): string | null {
      return Object.prototype.hasOwnProperty.call(store, key) ? store.get(key)! : null;
    },
    key(index: number): string | null {
      return Array.from(store.keys())[index] ?? null;
    },
    removeItem(key: string): void {
      store.delete(key);
    },
    setItem(key: string, value: string): void {
      store.set(String(key), String(value));
    },
  };
}

function ensureStorage(name: 'localStorage' | 'sessionStorage'): void {
  const root = (typeof globalThis !== 'undefined' ? globalThis : undefined) as
    | Record<string, unknown>
    | undefined;
  if (!root) return;
  const existing = root[name] as StorageLike | undefined;
  const usable =
    existing &&
    typeof existing.setItem === 'function' &&
    typeof existing.removeItem === 'function' &&
    typeof existing.getItem === 'function';
  if (!usable) {
    root[name] = createMemoryStorage();
  }
}

ensureStorage('localStorage');
ensureStorage('sessionStorage');

// jsdom does not implement window.matchMedia, which some components may probe.
if (typeof window !== 'undefined' && !window.matchMedia) {
  Object.defineProperty(window, 'matchMedia', {
    writable: true,
    value: (query: string) => ({
      matches: false,
      media: query,
      onchange: null,
      addListener: () => undefined,
      removeListener: () => undefined,
      addEventListener: () => undefined,
      removeEventListener: () => undefined,
      dispatchEvent: () => false,
    }),
  });
}
