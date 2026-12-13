// SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
// SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { parseLedger, reservation, responseJson, themedStage, usageOf } from './deep_research.mjs';

const history = readFileSync(new URL('../research/ledger.csv', import.meta.url), 'utf8');

test('old and current ledger shapes retain paid rows and fail closed on damage', () => {
  assert.ok(parseLedger(history).length >= 1);
  const [header, sample] = history.trimEnd().split(/\r?\n/);
  const legacy = [header, sample].map(line => line.split(',').slice(0, 11).join(',')).join('\n');
  assert.equal(parseLedger(legacy).length, 1);
  for (const damaged of ['', header, legacy + '\n' + legacy.split('\n')[1],
    legacy.replace(/,[\d.]+,20(\d\d-)/, ',NaN,20$1')]) {
    assert.throws(() => parseLedger(damaged));
  }
});

test('physical reservation covers full output and highest cache write tier', () => {
  assert.equal(reservation(30_000, 18_000, 5), 5);
  assert.equal(reservation(272_000, 18_000, 1), 6.16);
  assert.equal(reservation(272_001, 18_000, 1), 11.97);
  assert.throws(() => reservation(100, 100, NaN));
});

test('missing billing never settles as free and cache write details remain bounded', () => {
  assert.equal(usageOf({}), null);
  assert.equal(usageOf({usage: {input_tokens: 10, output_tokens: null}}), null);
  const record = {input_tokens: 100, output_tokens: 50, input_tokens_details: {cached_tokens: 20,
    cache_write_tokens: 60, cache_write_tokens_details: {ttl_30m_tokens: 40, ttl_12h_tokens: 20}}};
  assert.deepEqual(usageOf({usage: record}), {input: 100, output: 50, cached: 20, searches: 0, write30: 40, write12: 20});
  delete record.input_tokens_details.cache_write_tokens_details;
  assert.equal(usageOf({usage: record}).write12, 60);
  record.input_tokens_details.cache_write_tokens = 81;
  assert.equal(usageOf({usage: record}), null);
});

test('repeat passes use one base theme and preserve their pass number', () => {
  assert.deepEqual(themedStage('more-schools-2'), {theme: 'schools', pass: '2'});
  assert.deepEqual(themedStage('more-major-10'), {theme: 'major', pass: '10'});
  assert.equal(themedStage('more-social-1'), null);
  assert.equal(themedStage('more-unknown-2'), null);
});

test('HTTP and parser failures never expose response bodies', async () => {
  const marker = 'TEST_CREDENTIAL_DO_NOT_ECHO';
  await assert.rejects(responseJson(new Response(JSON.stringify({error: {code: marker}}), {status: 401})),
    error => error.status === 401 && error.message === 'OpenAI HTTP 401');
  await assert.rejects(responseJson(new Response(marker)), {message: 'OpenAI returned an unreadable response'});
});
