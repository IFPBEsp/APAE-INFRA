const { test, expect } = require('@playwright/test');

test('incrementa o contador a cada clique', async ({ page }) => {
  await page.goto('/');
  const botao = page.getByRole('button', { name: /Cliques/ });
  await botao.click();
  await botao.click();
  await expect(botao).toHaveText('Cliques: 2');
});

test('retorna 404 para rotas inexistentes', async ({ request }) => {
  const response = await request.get('/nao-existe');
  expect(response.status()).toBe(404);
});
