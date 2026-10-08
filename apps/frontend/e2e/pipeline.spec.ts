import { expect, test } from '@playwright/test';
import path from 'node:path';

const screenshots = process.env.PEAKCLIP_SCREENSHOTS;
test('detects a live chat spike and plays the generated MP4 in the browser', async ({ page, request }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Discover highlights' })).toBeVisible();
  await expect(page.getByText('1 live stream')).toBeVisible();
  const watch = page.getByRole('link', { name: 'Watch highlight' });
  await expect(watch).toBeVisible({ timeout: 65_000 });
  const listing = await request.get('/api/highlights');
  const clips = (await listing.json()).items;
  expect(clips).toHaveLength(1);
  expect(clips[0].status).toBe('COMPLETED');
  if (screenshots) await page.screenshot({ path: path.join(screenshots, 'discovery.png'), fullPage: true });
  await watch.click();
  const video = page.getByLabel('Highlight video');
  await expect(video).toBeVisible();
  await video.evaluate(async (element: HTMLVideoElement) => {
    element.muted = true;
    await element.play();
  });
  await expect.poll(() => video.evaluate((element: HTMLVideoElement) => element.currentTime)).toBeGreaterThan(0.4);
  await expect(page.getByText('Engagement spike', { exact: true })).toBeVisible();
  if (screenshots) await page.screenshot({ path: path.join(screenshots, 'viewer.png'), fullPage: true });

  await page.getByRole('link', { name: 'Live monitor' }).click();
  await expect(page.getByRole('heading', { name: 'Live monitor' })).toBeVisible();
  await expect(page.getByRole('list', { name: 'Recent chat' })).toBeVisible();
  await expect(page.getByRole('img', { name: /Chat volume against/ })).toBeVisible();
  const live = page.getByLabel('Live stream video');
  await expect.poll(() => live.evaluate((element: HTMLVideoElement) => element.readyState)).toBeGreaterThan(1);
  const livePosition = await live.evaluate(async (element: HTMLVideoElement) => {
    await element.play();
    return element.currentTime;
  });
  await expect.poll(() => live.evaluate((element: HTMLVideoElement) => element.currentTime))
    .toBeGreaterThan(livePosition + 0.3);
  if (screenshots) await page.screenshot({ path: path.join(screenshots, 'live-monitor.png'), fullPage: true });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await expect(page.getByRole('link', { name: 'Watch highlight' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  if (screenshots) await page.screenshot({ path: path.join(screenshots, 'mobile.png'), fullPage: true });
});

test('requires an authorized token for simulator actions', async ({ page }) => {
  await page.goto('/simulator');
  await page.getByLabel('Admin token').fill('wrong-token');
  await page.getByRole('button', { name: 'Trigger spike' }).click();
  await expect(page.getByRole('alert')).toContainText('Administrator authorization is required');
});
