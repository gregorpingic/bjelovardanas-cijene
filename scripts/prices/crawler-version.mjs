#!/usr/bin/env node
/**
 * Kontrolirane verzije izvornog crawlera (senko/cijene-api, git subtree u scripts/prices/cijene-api) – vlasnica 13. 12. 2026.
 * Evidencija: scripts/prices/crawler-versions.json (trenutna i prethodne verzije) i scripts/prices/CRAWLER_CHANGELOG.md (izmjene).
 * Koristi ga .github/workflows/cijene-nadzor.yml; bez ovisnosti (samo Node).
 *
 *   node scripts/prices/crawler-version.mjs record <upstream-sha> <repo-commit> <testovi: ok|fail> [izmjene-datoteka]
 *       → nova verzija postaje trenutna, prethodna ide u povijest; izmjene (git log izvornog projekta) u CRAWLER_CHANGELOG.md
 *   node scripts/prices/crawler-version.mjs rollback-target   → repo-commit zadnje ispravne prethodne verzije (za git checkout)
 *   node scripts/prices/crawler-version.mjs rolled-back <repo-commit-povratka> [razlog]
 *       → trenutna verzija = prethodna; automatska preuzimanja pauzirana dok se ne uključe (paused: false)
 *   node scripts/prices/crawler-version.mjs paused            → ispis „1” ako su automatska preuzimanja pauzirana
 *   node scripts/prices/crawler-version.mjs current            → upstream sha trenutne verzije
 */
import { readFileSync, writeFileSync, existsSync } from 'node:fs';

const FILE = new URL('./crawler-versions.json', import.meta.url);
const LOG = new URL('./CRAWLER_CHANGELOG.md', import.meta.url);
const day = () => new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Zagreb' }).format(new Date());

const load = () => (existsSync(FILE) ? JSON.parse(readFileSync(FILE, 'utf8')) : { paused: false, current: null, history: [] });
const save = (s) => writeFileSync(FILE, JSON.stringify(s, null, 2) + '\n');
const log = (lines) => {
  const head = existsSync(LOG) ? readFileSync(LOG, 'utf8') : '# Verzije izvornog crawlera (senko/cijene-api)\n\nNovije gore. Upisuje ih nadzor (.github/workflows/cijene-nadzor.yml); povratak: Actions → „Cijene – nadzor” → Run workflow → povratak.\n';
  const [title, ...rest] = head.split('\n\n');
  writeFileSync(LOG, [title, rest[0] ?? '', lines.join('\n'), ...rest.slice(1)].filter((x) => x !== undefined).join('\n\n').replace(/\n{3,}/g, '\n\n'));
};

const [cmd, a, b, c, d] = process.argv.slice(2);
const s = load();

if (cmd === 'record') {
  if (!a || !b) throw new Error('record <upstream-sha> <repo-commit> <ok|fail> [izmjene]');
  const changes = d && existsSync(d) ? readFileSync(d, 'utf8').split('\n').map((x) => x.trim()).filter(Boolean).slice(0, 60) : [];
  if (s.current) s.history = [s.current, ...s.history].slice(0, 20);
  s.current = { upstream: a, repo: b, at: day(), tests: c === 'ok' ? 'ok' : 'fail', changes: changes.length };
  save(s);
  log([`## ${day()} – ${a.slice(0, 7)} (testovi: ${c === 'ok' ? 'prošli' : 'nisu prošli'})`, ...(changes.length ? changes.map((x) => `- ${x}`) : ['- (bez popisa izmjena)'])]);
} else if (cmd === 'rollback-target') {
  const prev = s.history.find((h) => h.tests === 'ok');
  if (!prev) throw new Error('Nema prethodne ispravne verzije.');
  process.stdout.write(prev.repo);
} else if (cmd === 'rolled-back') {
  const idx = s.history.findIndex((h) => h.tests === 'ok');
  if (idx < 0) throw new Error('Nema prethodne ispravne verzije.');
  const prev = s.history[idx];
  const bad = s.current;
  s.history = s.history.slice(idx + 1);
  if (bad) s.history = [{ ...bad, rolledBack: day() }, ...s.history];
  s.current = { ...prev, restoredBy: a ?? null, restoredAt: day() };
  s.paused = true;
  s.pauseReason = b || 'povratak na prethodnu verziju';
  save(s);
  log([`## ${day()} – POVRATAK na ${prev.upstream.slice(0, 7)} (s ${bad?.upstream?.slice(0, 7) ?? '?'})`, `- razlog: ${s.pauseReason}`, '- automatska preuzimanja su pauzirana (crawler-versions.json → "paused": false za nastavak)']);
} else if (cmd === 'paused') process.stdout.write(s.paused ? '1' : '0');
else if (cmd === 'current') process.stdout.write(s.current?.upstream ?? '');
else {
  console.error('Upotreba: record | rollback-target | rolled-back | paused | current');
  process.exit(1);
}
