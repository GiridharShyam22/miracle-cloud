import { defineConfig } from "@playwright/test";
const port = process.env.WEB_PORT;
if (!port || !process.env.TEST_MAIL || !process.env.NIMBUS_PORT)
  throw Error("Run npm test for a disposable database");
const baseURL = "http://127.0.0.1:" + port;
export default defineConfig({
  testDir: "tests",
  timeout: 60000,
  workers: 1,
  reporter: "list",
  use: {
    baseURL,
    channel: "chrome",
    headless: true,
    trace: "off",
    screenshot: "off",
  },
  webServer: {
    command: "npm run preview -- --host 127.0.0.1 --strictPort --port " + port,
    url: baseURL,
    timeout: 30000,
  },
});
