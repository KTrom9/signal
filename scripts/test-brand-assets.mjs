import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
const read = path => readFileSync(new URL('../' + path, import.meta.url));
const html = read('index.html').toString();
const account = read('lib/account-ui.js').toString();
const css = read('lib/signal-redesign.css').toString();
const manifest = JSON.parse(read('manifest.webmanifest'));

test('SignalCue chrome and account use supplied assets without stale brand references', () => {
  assert.match(html, /class="brand"><img src="\/icons\/brand\/flat-horizontal.webp"/);
  assert.match(html, /id="signalMenuTitle"><img[^>]+premium-horizontal.webp/);
  assert.match(html, /signal-nav-brand-mark[^>]+premium-emblem.webp/);
  assert.match(html, /signal-notification-title[^>]*><img[^>]+flat-icon-borderless-emblem.webp/);
  assert.match(html, /property="og:image"[^>]+premium-banner-words.webp/);
  assert.match(account, /mark.src='\/icons\/brand\/premium-horizontal.webp'/);
  assert.match(account, /brand.src='\/icons\/brand\/flat-horizontal.webp'/);
  assert.match(css, /header \.brand img\{display:block!important/);
  for (const source of [html, account]) {
    assert.doesNotMatch(source, /src=['"]\/(signal.svg|icons\/signal-mark-black.svg)/);
    for (const [,path] of source.matchAll(/\/icons\/brand\/([\w.-]+\.(?:webp|png))/g)) assert.ok(read('icons/brand/' + path).length);
  }
});
test('install metadata preserves identity and valid icon dimensions', () => {
  assert.equal(manifest.id, '/');
  assert.equal(manifest.start_url, '/');
  assert.equal(manifest.short_name, 'SignalCue');
  for (const icon of manifest.icons) {
    const bytes = read(icon.src.slice(1));
    assert.ok(bytes.length > 0);
    if (icon.type === 'image/png') {
      const [w,h] = icon.sizes.split('x').map(Number);
      assert.equal(bytes.readUInt32BE(16),w);
      assert.equal(bytes.readUInt32BE(20),h);
    }
  }
  assert.ok(manifest.icons.some(icon => icon.purpose === 'maskable'));
});
