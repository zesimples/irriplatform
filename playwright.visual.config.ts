import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests/visual',
  timeout: 60_000,
  retries: 0,
  fullyParallel: false,
  workers: 1,
  reporter: [['list']],
  snapshotPathTemplate: '{testDir}/baseline/{arg}{ext}',
  use: {
    baseURL: 'http://127.0.0.1:8090',
    viewport: { width: 1600, height: 980 },
    colorScheme: 'dark',
    locale: 'en-US',
    timezoneId: 'Europe/Lisbon',
    deviceScaleFactor: 1,
  },
  webServer: {
    command: 'bash -lc "source .venv/bin/activate && uvicorn api.main:app --host 127.0.0.1 --port 8090"',
    url: 'http://127.0.0.1:8090/v1/ops/dashboard',
    timeout: 120_000,
    reuseExistingServer: true,
  },
});
