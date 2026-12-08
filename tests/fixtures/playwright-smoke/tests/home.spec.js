// @ts-check
const { test, expect } = require('@playwright/test');

test('exibe o título da página', async ({ page }) => {
  await page.goto('/');
  await expect(page).toHaveTitle('APAE Playwright Smoke');
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('APAE Playwright Smoke');
});

test('recebe variável de ambiente não sensível do workflow', async () => {
  test.skip(!process.env.CI, 'Validado apenas no CI.');
  expect(process.env.SMOKE_GREETING).toBe('ola-apae');
});
