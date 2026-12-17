import { defineConfig } from '@playwright/test';

/**
 * The built product in a browser. Needs the API with the demo centres:
 * `make demo`, `make run`, then `npm run e2e`. Another address of the API: API_URL.
 */
export default defineConfig({
  testDir: 'e2e',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? 'github' : 'list',
  use: {
    baseURL: 'http://localhost:5198',
    channel: 'chrome',
    timezoneId: 'Asia/Tashkent',
    trace: 'retain-on-failure',
  },
  projects: [
    { name: 'computer', use: { viewport: { width: 1280, height: 800 } } },
    { name: 'phone', use: { viewport: { width: 390, height: 844 }, hasTouch: true } },
  ],
  webServer: {
    command: 'npm run build && npx vite preview --port 5198 --strictPort',
    url: 'http://localhost:5198',
    reuseExistingServer: !process.env.CI,
  },
});
