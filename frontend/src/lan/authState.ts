// frontend/src/lan/authState.ts
let tokenNeeded = false;
const listeners = new Set<() => void>();

export function needsLanToken(): boolean {
  return tokenNeeded;
}

export function requireLanToken(): void {
  if (tokenNeeded) return;
  tokenNeeded = true;
  for (const listener of listeners) listener();
}

export function subscribeToLanAuth(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
