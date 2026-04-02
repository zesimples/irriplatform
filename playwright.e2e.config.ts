import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests/e2e',
  timeout: 75_000,
  retries: 0,
  fullyParallel: false,
  workers: 1,
  reporter: [['list']],
  use: {
    baseURL: 'http://127.0.0.1:8090',
    viewport: { width: 1600, height: 980 },
    colorScheme: 'dark',
    locale: 'en-US',
    timezoneId: 'Europe/Lisbon',
  },
  webServer: {
    command: 'bash -lc "source .venv/bin/activate && uvicorn api.main:app --host 127.0.0.1 --port 8090"',
    url: 'http://127.0.0.1:8090/v1/ops/dashboard',
    timeout: 120_000,
    reuseExistingServer: true,
  },
});
