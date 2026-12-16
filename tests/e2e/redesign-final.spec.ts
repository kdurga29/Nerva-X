import {test, expect} from '@playwright/test';
import {mkdirSync} from 'node:fs';

const routes = ['/', '/features', '/demo', '/pricing', '/about', '/contact', '/privacy', '/terms', '/refund-cancellation', '/digital-service-delivery', '/cookies', '/account-deletion', '/login', '/register'];
const output = 'docs/screenshots/redesign-verified';
mkdirSync(output, {recursive: true});

test('capture approved public redesign in light, dark and mobile modes', async ({page}) => {
  test.setTimeout(180000);
  for (const route of routes) {
    const name = route === '/' ? 'home' : route.slice(1).replaceAll('/', '-');
    await page.setViewportSize({width: 1440, height: 1000});
    await page.goto(route, {waitUntil: 'domcontentloaded', timeout: 30000});
    await page.evaluate(() => localStorage.setItem('nervax-theme', 'light'));
    await page.reload({waitUntil: 'domcontentloaded'});
    await expect(page.locator('body')).toBeVisible();
    await page.screenshot({path: `${output}/${name}-light-desktop.png`, fullPage: false, animations: 'disabled'});
    const theme = page.getByRole('button', {name: 'Switch to dark mode'});
    if (await theme.count()) {
      await theme.click();
      await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
      await page.screenshot({path: `${output}/${name}-dark-desktop.png`, fullPage: false, animations: 'disabled'});
      await page.getByRole('button', {name: 'Switch to light mode'}).click();
    }
    await page.setViewportSize({width: 390, height: 844});
    await page.screenshot({path: `${output}/${name}-light-mobile.png`, fullPage: false, animations: 'disabled'});
    const mobileTheme = page.getByRole('button', {name: 'Switch to dark mode'});
    if (await mobileTheme.count()) {
      await mobileTheme.click();
      await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark');
      await page.screenshot({path: `${output}/${name}-dark-mobile.png`, fullPage: false, animations: 'disabled'});
      await page.getByRole('button', {name: 'Switch to light mode'}).click();
    }
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy();
  }
});
