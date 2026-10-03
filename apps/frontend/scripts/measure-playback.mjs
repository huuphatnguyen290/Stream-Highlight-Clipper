import { chromium, devices } from 'playwright';

const [, , raw, profile = 'desktop'] = process.argv;
const url = new URL(raw ?? 'http://127.0.0.1/');
if ((!url.hostname.endsWith('.cloudfront.net') && !['127.0.0.1', 'localhost'].includes(url.hostname))
  || !/^\/clips\/[a-z0-9-]+\/?$/i.test(url.pathname) || !['desktop', 'mobile'].includes(profile)) {
  throw new Error('Usage: node scripts/measure-playback.mjs <CloudFront or local viewer URL> [desktop|mobile]');
}

const browser = await chromium.launch();
const samples = [];
try {
  const context = await browser.newContext(devices[profile === 'mobile' ? 'Pixel 7' : 'Desktop Chrome']);
  for (let attempt = 0; attempt < 5; attempt++) {
    const page = await context.newPage();
    const responses = new Map();
    page.on('response', async response => {
      if (new URL(response.url()).pathname.endsWith('.mp4')) {
        responses.set(response.url(), {
          cache: await response.headerValue('x-cache'),
          status: response.status(),
        });
      }
    });
    if (profile === 'mobile') {
      const session = await context.newCDPSession(page);
      await session.send('Network.emulateNetworkConditions', {
        offline: false, latency: 75, downloadThroughput: 200_000, uploadThroughput: 93_750,
        connectionType: 'cellular4g',
      });
    }
    const started = performance.now();
    await page.goto(url.toString());
    const video = page.getByLabel('Highlight video');
    const playToFrameMs = await video.evaluate(async element => {
      element.muted = true;
      const started = performance.now();
      const frame = new Promise(resolve => element.requestVideoFrameCallback(() => resolve(performance.now())));
      await element.play();
      return (await frame) - started;
    }, undefined, { timeout: 15_000 });
    samples.push({
      navigationToFirstFrameMs: Number((performance.now() - started).toFixed(2)),
      playToFirstFrameMs: Number(playToFrameMs.toFixed(2)), mediaResponses: [...responses.values()],
    });
    await page.close();
  }
} finally {
  await browser.close();
}
console.log(JSON.stringify({ benchmark: 'browser-playback', measuredAt: new Date().toISOString(),
  host: url.hostname, profile, throttling: profile === 'mobile' ? '75 ms RTT, 1.6 Mbps down, 0.75 Mbps up' : 'none',
  samples }, null, 2));
