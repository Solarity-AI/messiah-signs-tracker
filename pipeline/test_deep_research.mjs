// SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
// SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
import assert from 'node:assert/strict';
import { copyFileSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { spawnSync } from 'node:child_process';
import test from 'node:test';
import { knownEventInventory, parseLedger, reservation, responseJson, spent, themedStage, unpricedFailureProof, usageOf, withinCap } from './deep_research.mjs';

const history = readFileSync(new URL('../research/ledger.csv', import.meta.url), 'utf8');

test('the verified opening ledger counts as $50 with exact settlement and reservations after resumption', () => {
  const rows = parseLedger(history).slice(0, 38);
  assert.deepEqual(spent(rows), {recorded: 37_539_210n, hold: 12_460_790n, failedReserve: 0n, committed: 50_000_000n, open: 0});
  const withRuns = spent([...rows, {cost_usd: '0.125001'}, {reserve_usd: '5.00'}]);
  assert.equal(withRuns.committed, 55_125_001n);
  assert.equal(withRuns.open, 1);
  assert.equal(withinCap(45_000_000n, '5.000000'), true);
  assert.equal(withinCap(45_000_001n, '5.000000'), false);
  assert.equal(withinCap(withRuns.committed, '0.000001'), false);
  assert.throws(() => spent(rows.slice(1)), /checkpoint mismatch/);
  assert.throws(() => spent([{...rows[0], cost_usd: '0.0001'}, ...rows.slice(1)]), /checkpoint mismatch/);
});

test('a provider-confirmed failure without usage preserves its full reserve without occupying a slot', () => {
  const failure = {id: 'resp_123', status: 'failed', service_tier: 'default', usage: null,
    error: {code: 'server_is_overloaded', message: 'untrusted error details'}};
  assert.deepEqual(unpricedFailureProof(failure, failure.id), {
    id: failure.id, status: failure.status, service_tier: 'default', error_code: failure.error.code, usage: null});
  assert.equal(unpricedFailureProof(failure, 'resp_456'), null);
  assert.equal(unpricedFailureProof({...failure, status: 'completed'}, failure.id), null);
  assert.equal(unpricedFailureProof({...failure, usage: {}}, failure.id), null);
  const opening = history.trimEnd().split(/\r?\n/).slice(0, 39).join('\n');
  const row = '2026-12-13T04:35:00.000Z,JUD-stage-more-commentary-2,resp_123,soonest,failed_unpriced,,,,,,,5,,';
  const validated = parseLedger(opening + '\n' + row);
  const totals = spent([...validated, {cost_usd: '', reserve_usd: '5', status: 'queued'}]);
  assert.equal(totals.recorded, 37_539_210n);
  assert.equal(totals.committed, 60_000_000n);
  assert.equal(totals.failedReserve, 5_000_000n);
  assert.equal(totals.open, 1);
  assert.throws(() => parseLedger(opening + '\n' + row.replace(',5,,', ',,,')));
  assert.throws(() => parseLedger(opening + '\n' + row.replace('resp_123', '')));
  assert.throws(() => parseLedger(opening + '\n' + row.replace(',,,,,,,5', ',,,,,0.0000,,5')));
});

test('collection persists a failed reserve and settles another response in the same invocation', t => {
  const root = mkdtempSync(join(tmpdir(), 'tracker-collect-'));
  t.after(() => rmSync(root, {force: true, recursive: true}));
  mkdirSync(join(root, 'pipeline'));
  mkdirSync(join(root, 'research'));
  for (const file of ['deep_research.mjs', 'budget.json']) {
    copyFileSync(new URL('./' + file, import.meta.url), join(root, 'pipeline', file));
  }
  const opening = history.trimEnd().split(/\r?\n/).slice(0, 39);
  const queued = (run, id) => `2026-12-13T04:35:00.000Z,${run},${id},soonest,queued,,,,,,,5,,`;
  const ledger = join(root, 'research', 'ledger.csv');
  writeFileSync(ledger, [...opening, queued('JUD-stage-more-commentary-2', 'resp_123'),
    queued('ZOR-stage-more-schools-2', 'resp_456')].join('\n') + '\n');
  const fixture = join(root, 'offline.mjs');
  writeFileSync(fixture, `globalThis.fetch = async (url, req) => {
    const id = url.split('/').pop();
    if (req.method !== 'GET' || !['resp_123', 'resp_456'].includes(id)) throw new Error('Unexpected mock call');
    const status = id === 'resp_123' ? 'failed' : 'cancelled';
    const usage = id === 'resp_123' && !process.env.RECONCILED ? null : {input_tokens: 10, output_tokens: 25};
    return Response.json({id, status, usage, service_tier: 'default', error: {code: 'server_is_overloaded'}});
  };`);
  const collect = (...flags) => {
    const result = spawnSync(process.execPath, ['--import', pathToFileURL(fixture).href,
      join(root, 'pipeline', 'deep_research.mjs'), 'collect', ...flags],
      {encoding: 'utf8', env: {...process.env, DEEP_RESEARCH_KEY_FILE: fixture,
        RECONCILED: flags.includes('--reconcile-holds') ? '1' : ''}});
    assert.equal(result.status, 0, result.stdout + result.stderr);
    return parseLedger(readFileSync(ledger, 'utf8'));
  };
  const first = collect();
  assert.equal(first[38].status, 'failed_unpriced');
  assert.equal(first[38].cost_usd, '');
  assert.equal(first[39].status, 'cancelled');
  assert.ok(Number(first[39].cost_usd) > 0);
  assert.equal(spent(first).failedReserve, 5_000_000n);
  assert.equal(spent(first).open, 0);
  const proof = JSON.parse(readFileSync(join(root, 'raw', first[38].run + '.unpriced.json')));
  assert.equal(proof.id, first[38].response_id);
  const later = collect('--reconcile-holds');
  assert.equal(later[38].status, 'failed');
  assert.ok(Number(later[38].cost_usd) > 0);
  assert.equal(spent(later).failedReserve, 0n);
});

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

test('themed prompts exclude every grouped event and only accept compatible reviewed snapshots', t => {
  const root = mkdtempSync(join(tmpdir(), 'tracker-inventory-'));
  t.after(() => rmSync(root, {force: true, recursive: true}));
  const stored = join(root, 'data', 'signs', 'CHR.json');
  const staged = join(root, 'raw', 'reviewed-catalog', 'CHR.json');
  mkdirSync(join(root, 'data', 'signs'), {recursive: true});
  mkdirSync(join(root, 'raw', 'reviewed-catalog'), {recursive: true});
  const event = (id, title, locator) => ({id, title, tradition: 'CHR',
    quotes: [{work: 'Work', locator, text: 'omit quotation text'}], evidence: [{claim: 'omit evidence'}]});
  const primary = event('CHR-001', 'First event', '1');
  const alias = event('CHR-002', 'Second event', '2');
  const group = {...primary, related_signs: [primary, alias]};
  const addition = event('CHR-003', 'Third event', '3');
  const save = (path, rows) => writeFileSync(path, JSON.stringify(rows));
  const inventory = () => knownEventInventory('CHR', root);
  save(stored, [group]);
  assert.deepEqual(inventory().split('\n').slice(1), ['CHR-001 First event | Work 1', 'CHR-002 Second event | Work 2']);
  save(staged, [group, addition]);
  const expected = inventory();
  assert.match(expected, /CHR-003 Third event \| Work 3/);
  assert.doesNotMatch(expected, /omit quotation text|omit evidence/);
  save(stored, [group, addition]);
  save(staged, [group]);
  assert.equal(inventory(), expected);
  save(staged, [{...group, evidence: []}]);
  assert.throws(inventory, /conflicts/);
});

test('HTTP and parser failures never expose response bodies', async () => {
  const marker = 'TEST_CREDENTIAL_DO_NOT_ECHO';
  await assert.rejects(responseJson(new Response(JSON.stringify({error: {code: marker}}), {status: 401})),
    error => error.status === 401 && error.message === 'OpenAI HTTP 401');
  await assert.rejects(responseJson(new Response(marker)), {message: 'OpenAI returned an unreadable response'});
});
