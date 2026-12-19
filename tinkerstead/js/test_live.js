// The market frame's address: only well-formed symbols, only TradingView.
'use strict';
const test = require('node:test');
const assert = require('node:assert');
const L = require('../web/live-core.js');

test('symbols are tidied or refused', () => {
  assert.strictEqual(L.tidy(' nasdaq:aapl '), 'NASDAQ:AAPL');
  for (const bad of ['AAPL', 'javascript:alert(1)', 'A:B"}', 'https://x', '']) assert.strictEqual(L.tidy(bad), '', bad);
});

test('the frame points only at TradingView and carries my symbols first', () => {
  const src = L.frameSrc(['BSE:INFY'], true);
  assert.ok(src.startsWith('https://s.tradingview.com/embed-widget/market-overview/?locale=en#'));
  const config = JSON.parse(decodeURIComponent(src.split('#')[1]));
  assert.strictEqual(config.colorTheme, 'dark');
  assert.deepStrictEqual(config.tabs[0], {title: 'Mine', symbols: [{s: 'BSE:INFY'}]});
  assert.strictEqual(JSON.parse(decodeURIComponent(L.frameSrc([], false).split('#')[1])).tabs[0].title, 'India');
});
