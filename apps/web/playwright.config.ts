import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  testMatch: "*.e2e.ts",
  fullyParallel: true,
  outputDir: "node_modules/.cache/playwright",
  use: {
    ...devices["Pixel 7"],
    channel: "chrome",
    baseURL: "http://localhost:3000",
    trace: "retain-on-failure",
    // Login links lead to port 3000. The tests use their own port, so a running dev server is safe.
    launchOptions: { args: ["--host-resolver-rules=MAP localhost:3000 127.0.0.1:3010, MAP *.test 127.0.0.1"] },
  },
  webServer: [
    {
      command: "node scripts/serve-sample.mjs",
      cwd: "../widget",
      url: "http://127.0.0.1:5510",
      env: { PORT: "5510" },
    },
    {
      command: "uv run python scripts/serve_fake.py",
      cwd: "../../services/api",
      url: "http://127.0.0.1:8910/healthz",
    },
    {
      command: "node ../widget/scripts/build.mjs && next build && next start -p 3010",
      url: "http://localhost:3010/login",
      env: { API_URL: "http://127.0.0.1:8910" },
      timeout: 120_000,
    },
  ],
});
