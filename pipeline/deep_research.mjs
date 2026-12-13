// SPDX-FileCopyrightText: 2026 Solarity AI LLC <https://solarityai.com>
// SPDX-License-Identifier: LicenseRef-Solarity-AI-Use
// OpenAI deep research runs for this project, with its own ledger and a hard budget cap (pipeline/budget.json).
// Adapted from the Solarity deep-research runner. Node 20+, no packages.
//
//   node pipeline/deep_research.mjs prompt  ISL-SUN 1          print the filled prompt
//   node pipeline/deep_research.mjs submit  ISL-SUN 1 [--window 8h|2h|soonest]
//   node pipeline/deep_research.mjs collect [--wait]           save finished runs to research/
//   node pipeline/deep_research.mjs status
import { readFileSync, writeFileSync, existsSync, mkdirSync, appendFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { homedir } from 'node:os';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const P = (...a) => join(ROOT, ...a);
const LEDGER = P('research', 'ledger.csv');
const COLS = ['submitted_at', 'run', 'response_id', 'window', 'status', 'input_tokens', 'cached_tokens', 'output_tokens', 'search_calls', 'cost_usd', 'finished_at'];
const STAGES = { 1: 'stage-1-inventory.md', 2: 'stage-2-evidence.md', full: 'stage-full.md' };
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
  });
  const text = await res.text();
  if (!res.ok) { const e = new Error(`${res.status} ${text.slice(0, 300)}`); e.status = res.status; throw e; }
  return JSON.parse(text);
}

const readLedger = () => !existsSync(LEDGER) ? [] : readFileSync(LEDGER, 'utf8').trim().split('\n').slice(1).filter(Boolean)
  .map(l => Object.fromEntries(l.split(',').map((v, i) => [COLS[i], v])));
function writeLedger(rows) {
  mkdirSync(dirname(LEDGER), { recursive: true });
  writeFileSync(LEDGER, [COLS.join(','), ...rows.map(r => COLS.map(k => r[k] ?? '').join(','))].join('\n') + '\n');
}
function cost(u, window) {
  const p = u.input > PRICE.longAbove ? PRICE.long : PRICE.short;
  return (((u.input - u.cached) * p.in + u.cached * p.cached + u.output * p.out) / 1e6) * (DISCOUNT[window] ?? 1) + u.searches * PRICE.search;
}

// traditions.yaml uses anchors and merge keys, so the same PyYAML the pipeline uses reads it.
function tradition(code) {
  const py = 'import json,sys,yaml;print(json.dumps(yaml.safe_load(open(sys.argv[1],encoding="utf-8"))))';
  const all = JSON.parse(execFileSync('python', ['-c', py, P('data', 'traditions.yaml')], { encoding: 'utf8' })).traditions;
  const t = all.find(x => x.code === code);
  if (!t) throw new Error(`unknown tradition ${code}`);
  const sources = t.sources.map(s => `- ${s.id}: ${s.work} ${s.commit ? ` (https://github.com/${s.repo}/blob/${s.commit}/${s.path})` : ' (no pinned file yet: use source_id null and give the URL you read)'}`);
  return { code, name: t.name, figure: t.figure, sources: sources.join('\n') };
}

function promptText(code, stage) {
  const t = tradition(code);
  let prev = '';
  if (Number(stage) > 1) {
    const f = P('research', `${code}-stage-${stage - 1}.json`);
    if (!existsSync(f)) throw new Error(`stage ${stage} needs research/${code}-stage-${stage - 1}.json (collect stage ${stage - 1} first)`);
    prev = '```json\n' + readFileSync(f, 'utf8').trim() + '\n```';
  }
  const fill = s => s.replaceAll('{{TRADITION_NAME}}', t.name).replaceAll('{{TRADITION_CODE}}', t.code).replaceAll('{{FIGURE}}', t.figure)
    .replaceAll('{{SOURCES}}', t.sources).replaceAll('{{PREVIOUS}}', prev).replaceAll('{{TODAY}}', new Date().toISOString().slice(0, 10));
  return fill(readFileSync(P('docs', 'prompts', STAGES[stage]), 'utf8')) + '\n\n' + fill(readFileSync(P('docs', 'prompts', '_rules.md'), 'utf8'));
}

function spent(rows) {
  const done = rows.filter(r => r.cost_usd).reduce((s, r) => s + Number(r.cost_usd), 0);
  const open = rows.filter(r => !r.cost_usd && !['failed', 'cancelled'].includes(r.status)).length;
  return { done, open, committed: done + open * budget.reservePerRunUsd };
}

async function submit(code, stage, window) {
  if (!STAGES[stage]) throw new Error(`stage must be one of ${Object.keys(STAGES).join(', ')}`);
  const rows = readLedger();
  const s = spent(rows);
  if (s.committed + budget.reservePerRunUsd > budget.capUsd) {
    console.log(c.y(`⏸ budget stop: $${s.committed.toFixed(2)} committed of the $${budget.capUsd} cap; ask the owner to raise pipeline/budget.json capUsd`));
    return;
  }
  const body = w => ({
    model: budget.model, input: promptText(code, stage), reasoning: { effort: budget.effort },
    tools: [{ type: 'web_search' }], background: true, store: true, max_tool_calls: budget.maxToolCalls,
    max_output_tokens: budget.maxOutputTokens, metadata: { project: 'messiah-signs-tracker', run: `${code}-stage-${stage}` },
    ...(w !== 'soonest' ? { background_options: { completion_window: w } } : {}),
  });
  let used = window, resp;
  try { resp = await api('POST', '/responses', body(window)); }
  catch (e) { if (window === 'soonest' || e.status !== 400) throw e; used = 'soonest'; resp = await api('POST', '/responses', body('soonest')); }
  rows.push({ submitted_at: new Date().toISOString(), run: `${code}-stage-${stage}`, response_id: resp.id, window: used, status: resp.status || 'queued' });
  writeLedger(rows);
  console.log(c.g(`✅ ${code} stage ${stage} submitted · ${resp.id} · window ${used} · status ${resp.status}`));
}

function extractJson(text) {
  const blocks = [...text.matchAll(/```json\s*([\s\S]*?)```/g)];
  if (!blocks.length) throw new Error('no ```json block in the output');
  return JSON.parse(blocks.at(-1)[1]);
}

async function collect() {
  const rows = readLedger();
  let open = 0;
  for (const r of rows) {
    if (r.cost_usd || ['failed', 'cancelled'].includes(r.status)) continue;
    const resp = await api('GET', `/responses/${r.response_id}`);
    r.status = resp.status;
    if (['queued', 'in_progress'].includes(resp.status)) { open++; continue; }
    const u = resp.usage || {};
    const usage = { input: u.input_tokens || 0, cached: u.input_tokens_details?.cached_tokens || 0, output: u.output_tokens || 0,
      searches: (resp.output || []).filter(o => o.type === 'web_search_call').length };
    Object.assign(r, { input_tokens: usage.input, cached_tokens: usage.cached, output_tokens: usage.output, search_calls: usage.searches,
      cost_usd: cost(usage, r.window).toFixed(4), finished_at: new Date().toISOString() });
    mkdirSync(P('raw'), { recursive: true });
    writeFileSync(P('raw', `${r.run}.json`), JSON.stringify(resp, null, 2));
    if (resp.status === 'completed') {
      const text = (resp.output || []).filter(o => o.type === 'message').flatMap(o => o.content || []).map(x => x.text || '').join('\n');
      writeFileSync(P('research', `${r.run}.md`), `<!-- UNVERIFIED AI OUTPUT · ${r.response_id} · not published until checked -->\n\n${text}\n`);
      try { writeFileSync(P('research', `${r.run}.json`), JSON.stringify(extractJson(text), null, 2) + '\n'); console.log(c.g(`✅ ${r.run}: saved, $${r.cost_usd}`)); }
      catch (e) { console.log(c.r(`❌ ${r.run}: ${e.message}`)); }
    } else console.log(c.r(`❌ ${r.run}: ${resp.status} ${JSON.stringify(resp.error || resp.incomplete_details || '')}`));
  }
  writeLedger(rows);
  return open;
}

const [cmd, a, b] = process.argv.slice(2);
const flag = n => { const i = process.argv.indexOf(n); return i > 0 ? process.argv[i + 1] : undefined; };
try {
  if (cmd === 'prompt') console.log(promptText(a, b === 'full' ? 'full' : Number(b)));
  else if (cmd === 'submit') await submit(a, b === 'full' ? 'full' : Number(b), flag('--window') || budget.window);
  else if (cmd === 'collect') {
    let open = await collect();
    while (process.argv.includes('--wait') && open) { console.log(c.y(`⏳ ${open} still running; next check in 1 min`)); await new Promise(r => setTimeout(r, 60000)); open = await collect(); }
    if (!open) console.log(c.g('✅ nothing in flight'));
  } else if (cmd === 'status') {
    const rows = readLedger(); const s = spent(rows);
    rows.forEach(r => console.log(`${r.run} · ${r.status} · ${r.window} · $${r.cost_usd || '?'}`));
    console.log(`spent $${s.done.toFixed(2)} · ${s.open} in flight · committed $${s.committed.toFixed(2)} of $${budget.capUsd} cap`);
  } else { console.log('usage: prompt|submit <CODE> <stage> | collect [--wait] | status'); process.exit(2); }
} catch (e) { console.log(c.r(`❌ ${e.message}`)); process.exit(1); }
