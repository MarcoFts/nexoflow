import "@testing-library/jest-dom/vitest";

// Polyfill ligero de ResizeObserver requerido por @xyflow/react en jsdom
if (typeof globalThis.ResizeObserver === "undefined") {
  globalThis.ResizeObserver = class ResizeObserver {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}
