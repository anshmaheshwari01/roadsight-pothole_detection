import { afterEach } from "vitest";
import { cleanup } from "@testing-library/react";

// jsdom has no canvas, object URLs or scrolling. Small stand-ins keep the pages testable.
HTMLCanvasElement.prototype.getContext = () => null;
URL.createObjectURL = () => "blob:test";
URL.revokeObjectURL = () => {};
Element.prototype.scrollIntoView = () => {};

afterEach(() => {
  cleanup();
  localStorage.clear();
});
