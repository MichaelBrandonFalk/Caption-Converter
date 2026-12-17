const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { loadBrowser } = require('./browser_harness.cjs');
const cases = JSON.parse(fs.readFileSync(path.join(__dirname, 'fixtures/caption_cases.json'), 'utf8'));

for (const c of cases) {
  test(c.name, async () => {
    const browser = loadBrowser();
    const parse = c.format === 'srt' ? 'parseSrtCues' : 'parseVttCues';
    browser.call('handleFiles', [{ name: `captions.${c.format}`, text: async () => c.source }]);
    if (c.error) {
      const report = await browser.call('convertSelectedFiles');
      assert.equal(report.length, 1);
      assert.match(report[0].error, new RegExp(c.error));
      const card = browser.elements.get('results').children[0];
      assert.match(card.children[0].textContent, /Failed.*captions\.(srt|vtt)/);
      assert.match(card.children[1].textContent, /source line \d+/);
      assert.match(card.children[1].textContent, /Text to review:/);
      assert.match(browser.elements.get('batch-summary').textContent, /0 converted, 1 failed/);
      assert.equal(browser.elements.get('download-batch').hidden, true);
      assert.equal(browser.alerts.length, 0);
      return;
    }
    await browser.call('convertSelectedFiles');
    assert.equal(browser.elements.get('results').children.length, 3);
    const cues = browser.call(parse, c.source);
    for (const ext of ['srt', 'vtt']) {
      const actual = browser.call(ext === 'srt' ? 'cuesToSrt' : 'cuesToVtt', cues);
      assert.equal(actual, c.expected_browser[ext]);
    }
    const actual = JSON.parse(JSON.stringify(cues));
    assert.equal(actual.length, c.expected_cues.length);
    actual.forEach((cue, index) => {
      assert.deepEqual(cue.text, c.expected_cues[index].text);
      assert.ok(Math.abs(cue.start - c.expected_cues[index].start) < 1e-8);
      assert.ok(Math.abs(cue.end - c.expected_cues[index].end) < 1e-8);
    });
    assert.equal(browser.call('prepareCaptionContent', c.source, c.format).replace(/\r\n|\r/g, '\n'), c.repaired_source.replace(/\r\n|\r/g, '\n'));
    if (c.name.startsWith('clean_')) assert.equal(browser.call('prepareCaptionContent', c.source, c.format), c.source);
    // Starting another file removes stale downloads before any validation failure.
    browser.call('handleFiles', [{name: 'other.srt', text: async () => ''}]);
    assert.equal(browser.elements.get('results').children.length, 0);
  });
}
