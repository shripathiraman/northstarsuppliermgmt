import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";
import { setAccessToken } from "../api/client";

afterEach(() => {
  cleanup();
  setAccessToken(null);
  if (window.location.pathname !== "/") {
    window.history.replaceState(null, "", "/");
  }
});

if (!URL.createObjectURL) {
  URL.createObjectURL = vi.fn(() => "blob:http://localhost/mock-blob");
}
if (!URL.revokeObjectURL) {
  URL.revokeObjectURL = vi.fn();
}
