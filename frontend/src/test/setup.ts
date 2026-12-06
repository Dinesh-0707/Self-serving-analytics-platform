import '@testing-library/jest-dom/vitest'

// Recharts measures its container; jsdom has no layout, so give it something to observe.
class ResizeObserverStub {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver = globalThis.ResizeObserver ?? ResizeObserverStub
