import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  // On a developer's computer the installed Chrome is used. The automatic checks download their own browser.
  use: { baseURL: "http://127.0.0.1:4173", channel: process.env.CI ? undefined : "chrome" },
  projects: [
    { name: "desktop", use: { viewport: { width: 1366, height: 900 } } },
    { name: "phone", use: { viewport: { width: 390, height: 844 }, hasTouch: true } },
  ],
  webServer: { command: "npx vite preview --host 127.0.0.1 --port 4173 --strictPort", port: 4173, reuseExistingServer: false },
});
