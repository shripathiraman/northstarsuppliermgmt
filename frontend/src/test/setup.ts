import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach, vi } from "vitest";
import { setAccessToken } from "../api/client";

// CC-13 T4: the full Workspace renders slowly when all 24 files run in parallel,
// so findBy*/waitFor get 5 s instead of the default 1 s. No assertion changes.
configure({ asyncUtilTimeout: 5000 });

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
