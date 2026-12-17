import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';

const html = readFileSync(new URL('../index.html', import.meta.url), 'utf8');
const code = html.slice(html.indexOf('const fmt='), html.indexOf('function render(){'));
const { fridayOnOrBefore, fridayChange, weeklyText, aggregateWeeklyText, agg, card } = runInNewContext(
  `${code}\n({ fridayOnOrBefore, fridayChange, weeklyText, aggregateWeeklyText, agg, card })`,
  { monthlyFollowerError: false, monthlyMetricsError: false, monthlyFollowerSource: 'current' },
);
const rows = (entries) => entries.map(([d, f]) => ({ d, f }));

test('weekly figures stay on the same two Friday snapshots through the following Thursday', () => {
  assert.equal(fridayOnOrBefore('2026-12-11'), '2026-12-11');
  assert.equal(fridayOnOrBefore('2026-12-16'), '2026-12-11');
  assert.equal(fridayOnOrBefore('2026-12-17'), '2026-12-11');
  assert.equal(fridayOnOrBefore('2026-12-18'), '2026-12-18');
  const S = { '10K Takes|Facebook': rows([
    ['2026-12-04', 100], ['2026-12-11', 125], ['2026-12-16', 145],
  ]) };
  const ix = {
    '10K Takes|Facebook|views_7d': rows([
      ['2026-12-04', 400], ['2026-12-11', 500], ['2026-12-16', 900],
    ]),
  };
  const key = ['10K Takes|Facebook'];
  const friday = fridayOnOrBefore('2026-12-16');
  assert.equal(fridayChange(key, S, ix, friday, 'followers').change, 25);
  assert.equal(fridayChange(key, S, ix, friday, 'views_7d').percent, 25);
  assert.equal(agg(key, S, ix, '2026-12-16', friday).f, 145, 'the current total remains daily');
  assert.equal(agg(key, S, ix, '2026-12-16', friday).g, 25, 'the weekly gain remains on Friday');
  const facebookCard = card('Facebook', agg(key, S, ix, '2026-12-16', friday));
  assert.doesNotMatch(facebookCard, /Followers collected:|Views collected:|Engagement collected:|Friday comparison:|Friday to Friday|vs prior Friday/);
  assert.match(facebookCard, /font-weight:600;margin-top:6px/);
  assert.match(facebookCard, /font-weight:600;margin-top:6px">\+25<\/div>/, 'follower change is a count');
  assert.match(facebookCard, /\+25\.0%/);
});

test('missing Friday data never falls back to another day or reports a partial total', () => {
  const S = {
    '10K Takes|Facebook': rows([['2026-12-04', 100], ['2026-12-11', 125]]),
    '10K Takes|Instagram': rows([['2026-12-04', 200], ['2026-12-10', 240], ['2026-12-12', 245]]),
  };
  const result = fridayChange(Object.keys(S), S, {}, '2026-12-11', 'followers');
  assert.equal(result.complete, false);
  assert.equal(result.change, null);
  assert.equal(weeklyText(result), '');
  const single = agg(['10K Takes|Instagram'], S, {}, '2026-12-12', '2026-12-11');
  assert.doesNotMatch(card('Instagram', single), /Missing Friday snapshot/);
  assert.doesNotMatch(card('Instagram', single), /Collection failed/);
  assert.doesNotMatch(card('Instagram', single), /Followers collected:|Views collected:|Engagement collected:/);
  const allPlatforms = card('All platforms', agg(Object.keys(S), S, {}, '2026-12-12', '2026-12-11'));
  assert.doesNotMatch(allPlatforms, /Collection failed/);
  assert.match(allPlatforms, /Partial coverage/);
});

test('a follower loss uses a signed count on the platform card', () => {
  const S = { '10K Takes|Threads': rows([['2026-12-04', 100], ['2026-12-11', 92]]) };
  const threadsCard = card('Threads', agg(['10K Takes|Threads'], S, {}, '2026-12-11', '2026-12-11'));
  assert.match(threadsCard, /font-weight:600;margin-top:6px">−8<\/div>/);
});

test('subsidiary groups show partial coverage when one account lacks its Friday snapshot', () => {
  const S = {
    'Wild Takes|Instagram': rows([['2026-12-04', 100], ['2026-12-11', 110]]),
    '10K Howls|Instagram': rows([['2026-12-04', 200], ['2026-12-10', 205]]),
  };
  const grouped = agg(Object.keys(S), S, {}, '2026-12-11', '2026-12-11');
  assert.equal(aggregateWeeklyText(grouped.weeklyFollowers), 'Partial coverage');
  assert.match(card('Instagram', grouped, true), /Partial coverage/);
  assert.doesNotMatch(card('Instagram', grouped, true), /Collection failed/);
  assert.doesNotMatch(card('10K Howls Instagram', agg(['10K Howls|Instagram'], S, {}, '2026-12-11', '2026-12-11')), /Missing Friday snapshot/);
});

test('main X keeps its Friday follower gain without calling later metric captures failures', () => {
  const key = '10K Takes|X/Twitter';
  const S = { [key]: rows([['2026-12-04', 46408], ['2026-12-11', 46541], ['2026-12-16', 46685]]) };
  const ix = {
    [`${key}|views_7d`]: rows([['2026-12-04', 794351], ['2026-12-12', 823121]]),
    [`${key}|engagements_7d`]: rows([['2026-12-04', 14507], ['2026-12-12', 9519]]),
  };
  const xCard = card('X/Twitter', agg([key], S, ix, '2026-12-16', '2026-12-11'));
  assert.match(xCard, /font-weight:600;margin-top:6px">\+133<\/div>/);
  assert.match(xCard, /823,121/);
  assert.doesNotMatch(xCard, /Missing Friday snapshot/);
  assert.doesNotMatch(xCard, /823,121\s*·\s*<span/);
  assert.doesNotMatch(xCard, /Collection failed/);
});
