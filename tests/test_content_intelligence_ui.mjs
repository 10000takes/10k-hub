import { readFileSync } from 'node:fs';
import { runInNewContext } from 'node:vm';
import assert from 'node:assert/strict';
import test from 'node:test';

const read = name => readFileSync(new URL('../'+name,import.meta.url),'utf8');
const { ciSafeLink, ciCreativeIdea, ciIdeaTeam, ciExperimentMetrics, ciExperimentStatus, ciSyncDiagnostic, ciRecommendedSignals } = runInNewContext(
  read('assets/content-intelligence.js')+'\n({ ciSafeLink, ciCreativeIdea, ciIdeaTeam, ciExperimentMetrics, ciExperimentStatus, ciSyncDiagnostic, ciRecommendedSignals })',
  { URL },
);

test('editorial suggestions separate the source headline from the original hook', () => {
  const headline = 'Minnesota Timberwolves defeat Portland in latest game';
  const idea = ciCreativeIdea({ title:headline, team:'Timberwolves' });
  assert.equal(idea.team,'Timberwolves');
  assert.equal(idea.format,'Reaction skit');
  assert.ok(!idea.hook.includes(headline));
  assert.equal(ciCreativeIdea({ team:'Wild',title:'Wild player injury update' }).format,'Fan discussion');
  assert.equal(ciIdeaTeam({ category:'Minnesota Culture' }),'Minnesota Culture');
  assert.equal(ciSafeLink('javascript:alert(1)'),'');
  assert.equal(ciSafeLink('https://user:password@example.test/'),'');
});

test('snapshot diagnostics distinguish expired access from missing configuration', () => {
  const current = JSON.parse(read('competitor-intelligence.json'));
  assert.equal(ciSyncDiagnostic({ accounts:[{error:'OAuthException: {"code":190,"error_subcode":463}'}] }),
    'Meta rejected all 1 Instagram requests because the Business Discovery access token expired.');
  assert.match(ciSyncDiagnostic({status:'needs_access'}),/configuration are missing/);
  assert.doesNotMatch(ciSyncDiagnostic({accounts:[{error:'permission missing'}]}),/expired/);
  if (current.accounts?.length && current.accounts.every(record=>record.error?.includes('Session has expired'))) {
    assert.match(ciSyncDiagnostic(current),new RegExp('all '+current.accounts.length+' Instagram requests'));
  }
});

test('experiments compare equal-age variants and preserve old Reviewed records', () => {
  const record = { sample:2,window:'24',measurements:[
    {variant:'control',age:24,value:10},{variant:'control',age:24,value:30},
    {variant:'test',age:24,value:30},{variant:'test',age:24,value:50},{variant:'test',age:168,value:10000},
  ] };
  assert.equal(ciExperimentMetrics(record).lift,100);
  assert.equal(ciExperimentMetrics(record).test,2);
  assert.equal(ciExperimentMetrics(record).ready,true);
  assert.equal(ciExperimentMetrics({...record,sample:3}).ready,false);
  assert.equal(ciExperimentStatus({status:'Reviewed'}),'Completed');
  assert.equal(ciExperimentStatus({status:'Archived'}),'Archived');
});

test('Overview shows only recommendations with reported uplift', () => {
  const result = ciRecommendedSignals({recommendations:[
    {topic:'unknown',evidence_json:'{}'},
    {topic:'a',evidence_json:'{"views_growth_uplift_fraction":0}'},
    {topic:'b',evidence_json:'{"views_growth_uplift_fraction":1.39}'},
  ]});
  assert.equal(result.length,2);
  assert.equal(result[0].evidence.views_growth_uplift_fraction,0);
  assert.equal(result[1].evidence.views_growth_uplift_fraction,1.39);
});
