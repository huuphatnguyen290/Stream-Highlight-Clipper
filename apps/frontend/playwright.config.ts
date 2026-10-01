import { defineConfig, devices } from '@playwright/test';
import path from 'node:path';

const root = path.resolve(process.cwd(), '../..');
const python = process.env.PEAKCLIP_TEST_PYTHON ?? 'python';
const data = path.join(root, '.runtime', `browser-${Date.now()}`);

export default defineConfig({
  testDir: './e2e',
  timeout: 75_000,
  expect: { timeout: 10_000 },
  workers: 1,
  use: { baseURL: 'http://127.0.0.1:4173', trace: 'retain-on-failure' },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: [
    {
      command: `"${python}" -m peakclip.server --port 8123 --data "${data}" --stream arena-finals --auto-spike`,
      cwd: root, url: 'http://127.0.0.1:8123/api/streams', timeout: 25_000,
      reuseExistingServer: false,
    },
    {
      command: 'npm run dev -- --host 127.0.0.1 --port 4173 --strictPort',
      url: 'http://127.0.0.1:4173', env: { PEAKCLIP_LOCAL_API: 'http://127.0.0.1:8123' },
      timeout: 30_000, reuseExistingServer: false,
    },
  ],
});
