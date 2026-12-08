const { defineConfig, devices } = require('@playwright/test');

const port = Number(process.env.PORT || 4173);
// Quando o workflow recebe base-url, os testes usam a aplicação já implantada
// e o servidor local não é iniciado.
const externalBaseURL = process.env.PLAYWRIGHT_BASE_URL;

module.exports = defineConfig({
  testDir: './tests',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  // Sem reporter configurado de propósito: o workflow reutilizável deve gerar
  // o relatório HTML mesmo quando o projeto usa apenas o reporter padrão.
  use: {
    baseURL: externalBaseURL || `http://127.0.0.1:${port}`,
    trace: 'on-first-retry',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: externalBaseURL
    ? undefined
    : {
        command: 'node server.js',
        url: `http://127.0.0.1:${port}`,
        reuseExistingServer: !process.env.CI,
        timeout: 30_000,
      },
});
