const test = require('node:test');
const assert = require('node:assert/strict');
const { spawnSync } = require('node:child_process');
const { loadBrowser } = require('./browser_harness.cjs');
const cases = require('./fixtures/caption_cases.json');
const goodSrt = '1\n00:00:01,000 --> 00:00:02,000\nHello captions.\n';
const goodVtt = 'WEBVTT\n\n00:00:03.000 --> 00:00:04.000\nAnother caption.\n';
const bad = cases.find(c => c.name === 'ambiguous_tail').source;
const file = (name, content) => ({ name, text: async () => content });

function allText(element) {
  return [element.textContent, ...element.children.map(allText)].join('\n');
}

test('mixed batch continues after failures and reports exact filenames and dialogue', async () => {
  const browser = loadBrowser();
  browser.call('handleFiles', [file('first.srt', goodSrt), file('review.srt', bad), file('last.vtt', goodVtt)]);
  const report = await browser.call('convertSelectedFiles');
  assert.equal(report.length, 3);
  assert.equal(report[0].outputs.length, 3);
  assert.ok(report[1].error);
  assert.equal(report[2].outputs.length, 3);
  assert.equal(report[0].outputs.find(o => o.ext === 'vtt').name, 'first.vtt');
  assert.equal(report[2].outputs.find(o => o.ext === 'vtt').name, 'last.normalized.vtt');
  assert.match(report[2].outputs.find(o => o.ext === 'srt').content, /00:00:03,000 --> 00:00:04,000\nAnother caption\./);
  assert.equal(browser.elements.get('results').children.length, 7);
  assert.match(allText(browser.elements.get('batch-summary')), /2 converted, 1 failed.*File 2: review.srt/s);
  assert.equal(browser.elements.get('batch-summary').children[0].children[0].children[0].href, '#failed-file-1');
  assert.match(allText(browser.elements.get('results').children[3]), /Failed.*review.srt.*Text to review:/s);
  assert.equal(browser.elements.get('convert-button').disabled, false);
});

test('unreadable files fail individually and markup in filenames stays literal text', async () => {
  const browser = loadBrowser();
  browser.call('handleFiles', [{ name: '<img src=x>.srt', text: async () => { throw new Error('Permission denied'); } }, file('works.srt', goodSrt)]);
  const report = await browser.call('convertSelectedFiles');
  assert.equal(report[0].error, 'Permission denied');
  assert.equal(report[1].outputs.length, 3);
  const card = browser.elements.get('results').children[0];
  assert.match(card.children[0].textContent, /<img src=x>.srt/);
  assert.equal(card.children[0].children.length, 0);
  assert.match(allText(card), /Permission denied/);
});

test('formats are applied consistently across SRT and VTT inputs', async () => {
  const browser = loadBrowser();
  browser.elements.get('to-srt').checked = false;
  browser.elements.get('to-ttml').checked = false;
  browser.call('handleFiles', [file('a.srt', goodSrt), file('b.vtt', goodVtt)]);
  const report = await browser.call('convertSelectedFiles');
  assert.deepEqual(Array.from(report, r => r.outputs.length), [1, 1]);
  assert.deepEqual(Array.from(report, r => r.outputs[0].name), ['a.vtt', 'b.normalized.vtt']);
});

test('busy batch retains files and format snapshot and prevents duplicate conversion', async () => {
  const browser = loadBrowser();
  let finishRead;
  const waiting = { name: 'waiting.srt', text: () => new Promise(resolve => { finishRead = resolve; }) };
  browser.call('handleFiles', [waiting]);
  const firstRun = browser.call('convertSelectedFiles');
  assert.equal(browser.elements.get('file-input').disabled, true);
  browser.call('handleFiles', [file('replacement.vtt', goodVtt)]);
  browser.elements.get('to-vtt').checked = false;
  await browser.call('convertSelectedFiles');
  finishRead(goodSrt);
  const report = await firstRun;
  assert.equal(report.length, 1);
  assert.equal(report[0].file, 'waiting.srt');
  assert.equal(report[0].outputs.length, 3);
  assert.match(allText(browser.elements.get('file-queue')), /waiting.srt/);
  assert.equal(browser.elements.get('file-input').disabled, false);
});

test('all failures give no downloadable outputs and a new selection clears stale results', async () => {
  const browser = loadBrowser();
  browser.call('handleFiles', [file('bad1.srt', bad), file('bad2.srt', bad)]);
  await browser.call('convertSelectedFiles');
  assert.match(browser.elements.get('batch-summary').textContent, /0 converted, 2 failed/);
  assert.equal(browser.elements.get('download-batch').hidden, true);
  assert.equal(browser.elements.get('results').children.length, 2);
  browser.call('handleFiles', [file('fresh.srt', goodSrt)]);
  assert.equal(browser.elements.get('results').children.length, 0);
  assert.equal(browser.elements.get('batch-summary').textContent, '');
  assert.equal(browser.elements.get('download-batch').hidden, true);
});

test('picker, drag and drop, and Clear retain all files and reset the batch', async () => {
  const browser = loadBrowser();
  const files = [file('a.srt', goodSrt), file('b.vtt', goodVtt)];
  browser.elements.get('file-input').listeners.change({ target: { files } });
  assert.equal(browser.elements.get('file-queue').children.length, 2);
  assert.match(browser.elements.get('convert-button').textContent, /2 files/);
  browser.elements.get('clear-files').listeners.click();
  assert.equal(browser.elements.get('file-queue').children.length, 0);
  browser.elements.get('dropzone').listeners.drop({ preventDefault() {}, dataTransfer: { files } });
  const report = await browser.call('convertSelectedFiles');
  assert.equal(report.length, 2);
});

test('empty selection and missing formats warn without discarding previous results', async () => {
  const browser = loadBrowser();
  await browser.call('convertSelectedFiles');
  assert.match(browser.alerts[0], /Choose one or more/);
  browser.call('handleFiles', [file('valid.srt', goodSrt)]);
  await browser.call('convertSelectedFiles');
  ['to-srt','to-vtt','to-ttml'].forEach(id => { browser.elements.get(id).checked = false; });
  await browser.call('convertSelectedFiles');
  assert.equal(browser.elements.get('results').children.length, 3);
  assert.match(browser.alerts[1], /Select at least one/);
});

test('download ZIP contains only successful outputs with distinct folders for duplicate names', async () => {
  const browser = loadBrowser();
  browser.call('handleFiles', [file('épisode.srt', goodSrt), file('bad.srt', bad), file('épisode.srt', goodSrt.replace('Hello captions.', 'Different dialogue.'))]);
  await browser.call('convertSelectedFiles');
  browser.elements.get('download-batch').listeners.click();
  assert.equal(browser.downloads.length, 1);
  const archive = Buffer.from(await browser.downloads[0].arrayBuffer());
  // An independent standard-library ZIP reader verifies the directory, UTF-8 names,
  // CRCs and exact bytes, including same-name inputs with different dialogue.
  const check = spawnSync('python3', ['-c', `
import io, sys, zipfile
with zipfile.ZipFile(io.BytesIO(sys.stdin.buffer.read())) as z:
    assert z.testzip() is None
    assert len(z.namelist()) == 6
    assert all(not name.startswith('2-') for name in z.namelist())
    assert b'Hello captions.' in z.read('1-épisode.srt/épisode.vtt')
    assert b'Different dialogue.' in z.read('3-épisode.srt/épisode.vtt')
    assert z.read('1-épisode.srt/épisode.normalized.srt').decode() == '1\\n00:00:01,000 --> 00:00:02,000\\nHello captions.\\n'
`], { input: archive });
  assert.equal(check.status, 0, check.stderr.toString());
});
