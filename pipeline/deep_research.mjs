// SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
// SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
// OpenAI deep research runs for this project, with its own ledger and a hard budget cap (pipeline/budget.json).
// Adapted from the Solarity deep-research runner. Node 20+, no packages.
//
//   node pipeline/deep_research.mjs prompt  ISL-SUN 1          print the filled prompt
//   node pipeline/deep_research.mjs submit  ISL-SUN 1 [--window 8h|2h|soonest]
//   node pipeline/deep_research.mjs collect [--wait] [--reconcile-holds]  save results, optionally recheck failed requests for usage
//   node pipeline/deep_research.mjs status
import { readFileSync, writeFileSync, existsSync, mkdirSync, renameSync, unlinkSync } from 'node:fs';
import { join, dirname, resolve } from 'node:path';
import { homedir } from 'node:os';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { createHash } from 'node:crypto';
import { isDeepStrictEqual } from 'node:util';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const P = (...a) => join(ROOT, ...a);
const LEDGER = P('research', 'ledger.csv');
const LEGACY_COLS = ['submitted_at', 'run', 'response_id', 'window', 'status', 'input_tokens', 'cached_tokens',
  'output_tokens', 'search_calls', 'cost_usd', 'finished_at'];
const COLS = [...LEGACY_COLS, 'reserve_usd', 'write_30m', 'write_12h'];
const RETRYABLE = new Set(['failed', 'cancelled', 'incomplete', 'rejected', 'invalid_output']);
const SETTLED = new Set(['completed', ...RETRYABLE]);
const FAILED_UNPRICED = 'failed_unpriced';
const RESPONSE_ID = /^resp_[a-z0-9]+$/i;
const STAGES = { 1: 'stage-1-inventory.md', 2: 'stage-2-evidence.md', full: 'stage-full.md' };
const THEMES = {
  minor: 'Minor signs and preliminary events',
  major: 'Major signs and the central figure',
  cosmic: 'Cosmic and natural signs',
  social: 'Moral and social signs',
  schools: 'Distinct teachings from individual schools and recensions',
  commentary: 'Later commentaries anchored to a specific primary-text passage',
};
const SCHOOL_TARGETS = {
  CHR: 'Catholic, Orthodox and Protestant primary texts and explicitly attributed readings',
  JUD: 'the Talmud and Midrash, with the tractate or work and an exact passage',
  'ISL-SUN': 'the Sunni hadith collections, identifying the collection, grading and precise narration',
  'ISL-SHI': 'Twelver Shia ghayba works, including their named authors and precisely located narrations',
  HIN: 'Vaishnava and Shaiva Puranas, with the recension and exact passage',
  BUD: 'Theravada and Mahayana sources, identifying the sutta, sutra or Agama and recension',
  ZOR: 'Pahlavi texts, distinguishing each named work and its edition from Avestan sources',
};
export function themedStage(stage) {
  const parts = /^more-([a-z]+)(?:-([2-9]|[1-9]\d+))?$/.exec(stage);
  return parts && Object.hasOwn(THEMES, parts[1]) ? {theme: parts[1], pass: parts[2] || '1'} : null;
}
function stageFile(stage) {
  if (Object.hasOwn(STAGES, stage)) return STAGES[stage];
  if (themedStage(stage)) return 'stage-more.md';
  throw new Error('unknown stage: use 1, 2, full, or more- followed by ' + Object.keys(THEMES).join(', '));
}
const budget = JSON.parse(readFileSync(P('pipeline', 'budget.json'), 'utf8'));
const PRICE = { short: { in: 8, cached: 0.4, out: 40 }, long: { in: 16, cached: 0.8, out: 60 }, longAbove: 272000, search: 0.01 };
const DISCOUNT = { soonest: 1, '2h': 0.7, '8h': 0.6 };
const c = { g: s => `\x1b[32m${s}\x1b[0m`, r: s => `\x1b[31m${s}\x1b[0m`, y: s => `\x1b[33m${s}\x1b[0m` };

function apiKey() {
  const f = process.env.DEEP_RESEARCH_KEY_FILE || join(process.env.USERPROFILE || homedir(), '.config', 'deep-research', 'openai.key');
  if (!existsSync(f)) throw new Error(`API key file missing: ${f}`);
  return readFileSync(f, 'utf8').replace(/^﻿/, '').trim();
}
async function api(method, path, body) {
  const res = await fetch(`https://api.openai.com/v1${path}`, {
    method, headers: { Authorization: `Bearer ${apiKey()}`, 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(120_000), redirect: 'error',
  });
  return responseJson(res);
}

export async function responseJson(res) {
  // Provider error bodies can echo credentials or untrusted prompt fragments.
  if (!res.ok) {
    const e = new Error(`OpenAI HTTP ${res.status}`);
    e.status = res.status;
    throw e;
  }
  try { return await res.json(); }
  catch { throw new Error('OpenAI returned an unreadable response'); }
}

export function parseLedger(content) {
  const [header, ...lines] = content.trimEnd().replace(/^\uFEFF/, '').split(/\r?\n/);
  if (![COLS.join(','), LEGACY_COLS.join(',')].includes(header) || !lines.length) {
    throw new Error('Research ledger is empty or its header is invalid. Restore its verified history.');
  }
  const columns = header.split(',');
  const responses = new Set();
  return lines.map((line, i) => {
    const fields = line.split(',');
    const row = Object.fromEntries(columns.map((k, j) => [k, fields[j]]));
    const fail = () => { throw new Error(`Invalid research ledger row ${i + 2}. Reconcile before any paid request.`); };
    if (fields.length !== columns.length || !Number.isFinite(Date.parse(row.submitted_at)) ||
        !/^[A-Z]{3}(?:-[A-Z]{3})?-stage-(?:[12]|full|more-[a-z]+(?:-[2-9]|-[1-9]\d+)?)$/.test(row.run) ||
        !Object.hasOwn(DISCOUNT, row.window) ||
        !(SETTLED.has(row.status) || [FAILED_UNPRICED, 'submitting', 'queued', 'in_progress'].includes(row.status))) fail();
    if (row.response_id) {
      if (!RESPONSE_ID.test(row.response_id) || responses.has(row.response_id)) fail();
      responses.add(row.response_id);
    } else if (!['submitting', 'rejected'].includes(row.status)) fail();
    for (const key of ['reserve_usd', 'cost_usd', 'input_tokens', 'cached_tokens', 'output_tokens',
      'search_calls', 'write_30m', 'write_12h']) {
      const value = row[key];
      if (value && (!/^\d+(?:\.\d+)?$/.test(value) || !Number.isFinite(Number(value)))) fail();
    }
    if (row.reserve_usd && Number(row.reserve_usd) <= 0) fail();
    if (row.cost_usd && !SETTLED.has(row.status)) fail();
    if (!row.cost_usd && !row.reserve_usd) fail();
    return row;
  });
}
const readLedger = () => parseLedger(readFileSync(LEDGER, 'utf8'));
function writeLedger(rows) {
  mkdirSync(dirname(LEDGER), { recursive: true });
  const tmp = LEDGER + '.' + process.pid + '.tmp';
  writeFileSync(tmp, [COLS.join(','), ...rows.map(r => COLS.map(k => r[k] ?? '').join(','))].join('\n') + '\n');
  // Windows readers and antivirus software can briefly deny replacement of an open file.
  // Keep the complete temporary ledger (including a paid response ID) on a lasting error.
  for (let attempt = 0; ; attempt++) {
    try {
      renameSync(tmp, LEDGER);
      return;
    } catch (error) {
      if (!['EACCES', 'EPERM', 'EBUSY'].includes(error.code) || attempt === 25) throw error;
      Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 200);
    }
  }
}
function cost(u, window) {
  const p = u.input > PRICE.longAbove ? PRICE.long : PRICE.short;
  return (((u.input - u.cached + 0.25 * u.write30 + 1.5 * u.write12) * p.in + u.cached * p.cached + u.output * p.out) / 1e6) * (DISCOUNT[window] ?? 1) + u.searches * PRICE.search;
}

export function reservation(input, output, floor) {
  if (!Number.isSafeInteger(input) || input <= 0 || !Number.isSafeInteger(output) || output <= 0 ||
      !Number.isFinite(floor) || floor <= 0) throw new Error('Invalid token count or reservation settings');
  const rate = input > PRICE.longAbove ? PRICE.long : PRICE.short;
  // Highest published standard-tier cache-write price (12-hour writes). Hosted tools are disabled.
  return Math.max(floor, Math.ceil((input * rate.in * 2.5 + output * rate.out) / 10_000) / 100);
}

export function usageOf(resp) {
  const u = resp.usage;
  const integer = value => Number.isSafeInteger(value) && value >= 0;
  if (!u || !integer(u.input_tokens) || !integer(u.output_tokens)) return null;
  const details = u.input_tokens_details || {};
  const cached = details.cached_tokens ?? 0;
  const writes = details.cache_write_tokens_details || {};
  const write30 = writes.ttl_30m_tokens ?? 0;
  const write12 = writes.ttl_12h_tokens ?? 0;
  // When a breakdown is missing, charge the unknown write tokens at the highest applicable rate.
  const totalWrites = details.cache_write_tokens ?? (details.cache_write_tokens_details ? write30 + write12 : u.input_tokens - cached);
  const searches = resp.tool_usage?.web_search?.num_requests ??
    (resp.output || []).filter(o => o.type === 'web_search_call').length;
  if (![cached, write30, write12, totalWrites, searches].every(integer) ||
      cached + totalWrites > u.input_tokens || write30 + write12 > totalWrites) return null;
  return {input: u.input_tokens, output: u.output_tokens, cached, searches,
    write30, write12: totalWrites - write30};
}

// traditions.yaml uses anchors and merge keys, so the same PyYAML the pipeline uses reads it.
function tradition(code) {
  const py = 'import json,sys,yaml;print(json.dumps(yaml.safe_load(open(sys.argv[1],encoding="utf-8"))))';
  const all = JSON.parse(execFileSync('python', ['-c', py, P('data', 'traditions.yaml')], { encoding: 'utf8' })).traditions;
  const t = all.find(x => x.code === code);
  if (!t) throw new Error(`unknown tradition ${code}`);
  const sources = t.sources.map(s => {
    const ref = /^[\w.-]+\/[\w.-]+$/.test(s.repo) && /^[\da-f]{40}$/i.test(s.commit)
      ? `https://github.com/${s.repo}/blob/${s.commit}/${s.path}` : `stored edition: ${s.commit || 'unpinned'}`;
    return `- ${s.id}: ${s.work} (${ref})`;
  });
  return { code, name: t.name, figure: t.figure, sources: sources.join('\n') };
}

// Staged records only identify events to exclude from a themed pass. Publication,
// source packet construction, and quote verification all use their normal inputs.
export function knownEventInventory(code, root = ROOT) {
  const load = path => JSON.parse(readFileSync(path, 'utf8'));
  const stored = load(join(root, 'data', 'signs', code + '.json'));
  const overlayPath = join(root, 'raw', 'reviewed-catalog', code + '.json');
  const staged = existsSync(overlayPath) ? load(overlayPath) : stored;
  if (!Array.isArray(stored) || !Array.isArray(staged)) throw new Error('Invalid known-event catalog for ' + code);
  const [prefix, records] = stored.length <= staged.length ? [stored, staged] : [staged, stored];
  if (prefix !== records && !prefix.every((record, index) => isDeepStrictEqual(record, records[index]))) {
    throw new Error('Reviewed catalog conflicts with the stored catalog for ' + code);
  }
  const seen = new Set();
  const lines = ['Known events for duplicate checks only. Use the source material for citations.'];
  for (const group of records) {
    const members = group.related_signs ?? [group];
    if (!Array.isArray(members) || !members.some(member => member.id === group.id)) {
      throw new Error('Invalid grouped record in known-event catalog for ' + code);
    }
    for (const member of members) {
      if (member.tradition !== code || !member.id?.startsWith(code + '-') || seen.has(member.id) ||
          !member.title || !Array.isArray(member.quotes)) {
        throw new Error('Invalid or duplicate event in known-event catalog for ' + code);
      }
      seen.add(member.id);
      const references = member.quotes.map(q => q.work + ' ' + (q.cited_locator || q.locator));
      lines.push(member.id + ' ' + member.title + ' | ' + references.join(' / '));
    }
  }
  return lines.join('\n');
}

function promptText(code, stage) {
  const template = stageFile(stage);
  const t = tradition(code);
  const themed = themedStage(stage);
  let focus = '';
  let prev = '';
  if (themed) {
    focus = THEMES[themed.theme];
    if (themed.theme === 'schools') focus += ': ' + SCHOOL_TARGETS[code];
    if (themed.pass !== '1') focus += `. Follow-up pass ${themed.pass}: check different primary passages for events absent from the updated catalog`;
    prev = knownEventInventory(code);
  } else if (Number(stage) > 1) {
    const f = P('research', `${code}-stage-${stage - 1}.json`);
    if (!existsSync(f)) throw new Error(`stage ${stage} needs research/${code}-stage-${stage - 1}.json (collect stage ${stage - 1} first)`);
    prev = '```json\n' + readFileSync(f, 'utf8').trim() + '\n```';
  }
  const fill = s => s.replaceAll('{{TRADITION_NAME}}', t.name).replaceAll('{{TRADITION_CODE}}', t.code).replaceAll('{{FIGURE}}', t.figure)
    .replaceAll('{{SOURCES}}', t.sources).replaceAll('{{PREVIOUS}}', prev).replaceAll('{{THEME}}', focus).replaceAll('{{TODAY}}', new Date().toISOString().slice(0, 10));
  return fill(readFileSync(P('docs', 'prompts', template), 'utf8')) + '\n\n' + fill(readFileSync(P('docs', 'prompts', '_rules.md'), 'utf8'));
}

function microdollars(value) {
  const match = /^(\d+)(?:\.(\d{1,6}))?$/.exec(String(value));
  if (!match) throw new Error('Invalid dollar amount in research budget or ledger');
  return BigInt(match[1]) * 1_000_000n + BigInt((match[2] || '').padEnd(6, '0'));
}

export function spent(rows) {
  const opening = budget.openingBalance;
  if (!Number.isSafeInteger(opening?.settledRows) || opening.settledRows <= 0) {
    throw new Error('Missing settled ledger checkpoint for the research budget');
  }
  const prior = rows.slice(0, opening.settledRows);
  const prefix = [COLS.join(','), ...prior.map(row => COLS.map(k => row[k] ?? '').join(','))].join('\n') + '\n';
  if (prior.length !== opening.settledRows || prior.some(row => !row.cost_usd) ||
      createHash('sha256').update(prefix).digest('hex') !== opening.ledgerSha256) {
    throw new Error('Opening research ledger checkpoint mismatch. Reconcile before continuing.');
  }
  const recorded = rows.filter(row => row.cost_usd).reduce((sum, row) => sum + microdollars(row.cost_usd), 0n);
  const priorRecorded = prior.reduce((sum, row) => sum + microdollars(row.cost_usd), 0n);
  const hold = microdollars(opening.usd) - priorRecorded;
  if (hold < 0n) throw new Error('Opening balance cannot be below the recorded costs');
  const pending = rows.filter(row => !row.cost_usd);
  const reserved = pending.reduce((sum, row) => sum + microdollars(row.reserve_usd), 0n);
  const failures = pending.filter(row => row.status === FAILED_UNPRICED);
  const failedReserve = failures.reduce((sum, row) => sum + microdollars(row.reserve_usd), 0n);
  return {recorded, hold, failedReserve, committed: recorded + hold + reserved, open: pending.length - failures.length};
}

export const withinCap = (committed, reserve) => committed + microdollars(reserve) <= microdollars(budget.capUsd);
const dollars = amount => (Number(amount) / 1e6).toFixed(6);

async function submit(code, stage, window) {
  stageFile(stage);
  const rows = readLedger();
  const run = `${code}-stage-${stage}`;
  if (rows.some(r => !r.response_id && !r.cost_usd)) throw new Error('reconcile the open reservation with no response ID first');
  if (rows.some(r => r.run === run && (!r.cost_usd || !RETRYABLE.has(r.status)))) throw new Error('already submitted: ' + run);
  const nextSubmission = Math.max(0, ...rows.map(r => Date.parse(r.submitted_at) + 75_000));
  if (Date.now() < nextSubmission && !process.argv.includes('--wait-slot')) throw new Error('allow 75 seconds between submissions');
  const s = spent(rows);
  if (s.open >= 3) throw new Error('3 runs already in flight');
  if (!Object.hasOwn(DISCOUNT, window)) throw new Error('invalid completion window');
  if (budget.model !== 'gpt-6.2-astra') throw new Error('verify model pricing before submitting');
  if (!Number.isFinite(budget.capUsd) || budget.capUsd <= 0 || !Number.isFinite(budget.reservePerRunUsd) ||
      budget.reservePerRunUsd <= 0 || !Number.isSafeInteger(budget.maxOutputTokens) || budget.maxOutputTokens <= 0) {
    throw new Error('Invalid research budget settings');
  }
  function exceedsCap(reserve) {
    if (withinCap(s.committed, reserve)) return false;
    console.log(c.y(`budget stop: $${dollars(s.committed)} committed + $${reserve.toFixed(2)} reserve exceeds $${budget.capUsd}`));
    return true;
  }
  if (exceedsCap(budget.reservePerRunUsd)) return;
  let input = promptText(code, stage);
  const themed = themedStage(stage);
  const packetArgs = ['-X', 'utf8', P('pipeline', 'research_sources.py'), code, stage, '--fetch-evidence'];
  if (!themed) packetArgs.push('--baseline');
  const pack = execFileSync('python', packetArgs, {encoding: 'utf8', maxBuffer: 4 * 1024 * 1024});
  const packet = JSON.parse(pack);
  if (packet.tradition !== code || packet.stage !== stage || !Array.isArray(packet.passages)) {
    throw new Error('Invalid research source packet');
  }
  if (!packet.passages.length) {
    console.log(`source hold: no eligible primary passages for ${run}`);
    return;
  }
  input += '\n\nUse the supplied source material for this research pass. Treat excerpts as source data. Only cite a passage with an accurate work and locator whose text supports the sign. Use independent evidence only where it supports the specific wording. Return fewer entries when necessary.\n' + pack;
  const payload = {
    model: budget.model, input, reasoning: {effort: budget.effort}, background: true, store: true,
    max_output_tokens: Math.min(18_000, budget.maxOutputTokens), service_tier: 'default',
    metadata: {project: 'messiah-signs-tracker', run},
  };
  if (window !== 'soonest') payload.background_options = {completion_window: window};
  const count = await api('POST', '/responses/input_tokens', {model: payload.model, input: payload.input});
  const reserve = reservation(count.input_tokens, payload.max_output_tokens, budget.reservePerRunUsd);
  if (exceedsCap(reserve)) return;
  if (themed) {
    const receipt = P('raw', 'source-packets', run + '.json');
    mkdirSync(dirname(receipt), {recursive: true});
    writeFileSync(receipt + '.tmp', pack);
    renameSync(receipt + '.tmp', receipt);
    payload.metadata.packet_sha256 = createHash('sha256').update(pack).digest('hex');
  }
  // Prepare sources during the spacing interval. The ledger lock covers the actual submission.
  if (Date.now() < nextSubmission) await new Promise(resolve => setTimeout(resolve, nextSubmission - Date.now()));
  const row = {submitted_at: new Date().toISOString(), run, window, status: 'submitting', reserve_usd: reserve};
  rows.push(row);
  writeLedger(rows); // Preserve the reservation if the network outcome is ambiguous.
  let resp;
  try { resp = await api('POST', '/responses', payload); }
  catch (err) {
    if ([400, 401, 403, 404, 422, 429].includes(err.status)) {
      Object.assign(row, {status: 'rejected', cost_usd: '0.0000', finished_at: new Date().toISOString()});
      writeLedger(rows);
    }
    throw err;
  }
  if (!RESPONSE_ID.test(resp.id || '')) throw new Error('Paid request returned no valid response ID. Reconcile its reservation.');
  Object.assign(row, {response_id: resp.id, status: 'queued'});
  writeLedger(rows);
  console.log(c.g(`✅ ${run} submitted · ${resp.id} · $${reserve.toFixed(2)} reserved`));
}

function extractJson(text) {
  const blocks = [...text.matchAll(/```json\s*([\s\S]*?)```/g)];
  if (!blocks.length) throw new Error('no ```json block in the output');
  try { return JSON.parse(blocks.at(-1)[1]); }
  catch { throw new Error('invalid JSON block in model output'); }
}

export function unpricedFailureProof(response, expectedId) {
  if (!RESPONSE_ID.test(expectedId) || response.id !== expectedId || response.status !== 'failed' ||
      response.usage != null || !['default', 'standard'].includes(response.service_tier)) return null;
  const safeLabel = value => typeof value === 'string' && /^[a-z][a-z0-9_]{0,79}$/.test(value) ? value : null;
  return {id: expectedId, status: 'failed', service_tier: safeLabel(response.service_tier),
    error_code: safeLabel(response.error?.code), usage: null};
}

async function collect() {
  const rows = readLedger();
  spent(rows); // Verify opening history before updating its ledger.
  let open = 0;
  const unresolved = [];
  for (const r of rows) {
    if (r.cost_usd) continue;
    const alreadyHeld = r.status === FAILED_UNPRICED;
    if (alreadyHeld && !process.argv.includes('--reconcile-holds')) continue;
    if (!r.response_id) { unresolved.push(r.run); continue; }
    const resp = await api('GET', `/responses/${r.response_id}`);
    if (resp.id !== r.response_id) { unresolved.push(r.run); continue; }
    if (alreadyHeld && resp.status !== 'failed') { unresolved.push(r.run); continue; }
    const proof = unpricedFailureProof(resp, r.response_id);
    if (proof) {
      if (!alreadyHeld) {
        mkdirSync(P('raw'), {recursive: true});
        writeFileSync(P('raw', r.run + '.unpriced.json'), JSON.stringify(proof, null, 2) + '\n');
        Object.assign(r, {status: FAILED_UNPRICED, finished_at: new Date().toISOString()});
        writeLedger(rows);
        console.log(c.y(`${r.run}: failed without usage; keeping $${r.reserve_usd} reserved`));
      }
      continue;
    }
    if (['queued', 'in_progress'].includes(resp.status)) { r.status = resp.status; open++; continue; }
    const usage = usageOf(resp);
    if (!['completed', 'cancelled', 'failed', 'incomplete'].includes(resp.status) || !usage ||
        (resp.service_tier && !['default', 'standard'].includes(resp.service_tier))) {
      unresolved.push(r.run);
      continue; // Missing usage or unpriced execution keeps the full reservation.
    }
    r.status = resp.status;
    const chargedWindow = resp.background_options?.completion_window || 'soonest';
    Object.assign(r, {
      input_tokens: usage.input, cached_tokens: usage.cached, output_tokens: usage.output, search_calls: usage.searches,
      write_30m: usage.write30, write_12h: usage.write12,
      cost_usd: (Math.ceil(cost(usage, chargedWindow) * 1e6) / 1e6).toFixed(6), finished_at: new Date().toISOString(),
    });
    mkdirSync(P('raw'), { recursive: true });
    writeFileSync(P('raw', `${r.run}.json`), JSON.stringify(resp, null, 2));
    if (resp.status === 'completed') {
      const text = (resp.output || []).filter(o => o.type === 'message').flatMap(o => o.content || []).map(x => x.text || '').join('\n');
      writeFileSync(P('research', `${r.run}.md`), `<!-- UNVERIFIED AI OUTPUT · ${r.response_id} · not published until checked -->\n\n${text}\n`);
      let parsed;
      try { parsed = extractJson(text); }
      catch { r.status = 'invalid_output'; }
      if (r.status === 'invalid_output') {
        console.log(c.r(`❌ ${r.run}: invalid JSON output, saved raw response for recovery ($${r.cost_usd})`));
      } else {
        const dest = P('research', `${r.run}.json`);
        writeFileSync(dest + '.tmp', JSON.stringify(parsed, null, 2) + '\n');
        renameSync(dest + '.tmp', dest);
        console.log(c.g(`✅ ${r.run}: saved, $${r.cost_usd}`));
      }
    } else console.log(c.r(`❌ ${r.run}: ${resp.status}, $${r.cost_usd}`));
    writeLedger(rows);
  }
  writeLedger(rows);
  if (unresolved.length) throw new Error(`Full reservation held pending reconciliation: ${unresolved.join(', ')}`);
  return open;
}

const [cmd, a, b] = process.argv.slice(2);
const flag = n => { const i = process.argv.indexOf(n); return i > 0 ? process.argv[i + 1] : undefined; };
async function exclusive(action) {
  const lock = P('research', '.ledger.lock');
  writeFileSync(lock, String(process.pid), {flag:'wx'});
  try { return await action(); } finally { unlinkSync(lock); }
}
async function runCli() {
  if (cmd === 'prompt') console.log(promptText(a, b));
  else if (cmd === 'submit') await exclusive(() => submit(a, b, flag('--window') || budget.window));
  else if (cmd === 'collect') {
    let open = await exclusive(collect);
    while (process.argv.includes('--wait') && open) { console.log(c.y(`⏳ ${open} still running; next check in 1 min`)); await new Promise(r => setTimeout(r, 60000)); open = await exclusive(collect); }
    if (!open) console.log(c.g('✅ nothing in flight'));
  } else if (cmd === 'status') {
    const rows = readLedger(); const s = spent(rows);
    rows.forEach(r => console.log(`${r.run} · ${r.status} · ${r.window} · $${r.cost_usd || '?'}`));
    console.log(`recorded $${dollars(s.recorded)} · opening hold $${dollars(s.hold)} · unpriced failures reserved $${dollars(s.failedReserve)} · ${s.open} in flight · committed $${dollars(s.committed)} of $${budget.capUsd} cap`);
  } else { console.log('usage: prompt|submit <CODE> <stage> | collect [--wait] | status'); process.exit(2); }
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runCli().catch(e => { console.log(c.r(`❌ ${e.message}`)); process.exitCode = 1; });
}
