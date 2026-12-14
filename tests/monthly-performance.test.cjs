const test=require('node:test');
const assert=require('node:assert/strict');
const {aggregate,mom,csv,previous,monthEnd,xEstimateRows}=require('../assets/monthly-performance.js');
const f=(d,p,v)=>({d,a:'10K Takes',p,f:v});
const v=(d,p,m,n)=>({d,a:'10K Takes',p,m,v:n});
test('exact follower month boundaries, negative growth, and duplicate snapshots',()=>{
 const x=aggregate([f('2026-10-31','Facebook',100),f('2026-11-30','Facebook',90),f('2026-11-30','Facebook',89)],[],[],'2026-12-09');
 assert.equal(x.cells['2026-11'].Facebook.followers.value,-11);
 assert.equal(x.cells['2026-10'].Facebook.followers.value,null);
 assert.equal(x.totals['2026-11'].followers.value,-11);
});
test('missing boundary is unavailable rather than zero',()=>{
 const x=aggregate([f('2026-11-01','Facebook',10),f('2026-11-30','Facebook',20)],[],[],'2026-12-09');
 assert.equal(x.cells['2026-11'].Facebook.followers.value,null);
 assert.equal(x.totals['2026-11'].followers.value,null);
});
test('MTD uses latest snapshot and remains partial',()=>{
 const x=aggregate([f('2026-11-30','Facebook',10),f('2026-12-02','Facebook',13)],[],[],'2026-12-09');
 assert.equal(x.cells['2026-12'].Facebook.followers.value,3);
 assert.equal(x.totals['2026-12'].followers.complete,false);
});
test('current month shows observed follower change when prior boundary is missing',()=>{
 const x=aggregate([f('2026-11-29','X/Twitter',46355),f('2026-12-01','X/Twitter',46389),f('2026-12-10','X/Twitter',46506)],[],[],'2026-12-10');
 assert.equal(x.cells['2026-12']['X/Twitter'].followers.value,117);
 assert.equal(x.cells['2026-12']['X/Twitter'].followers.complete,false);
 assert.match(x.cells['2026-12']['X/Twitter'].followers.note,/2026-12-01 to 2026-12-10 only/);
 assert.match(x.cells['2026-12']['X/Twitter'].followers.note,/earlier growth is excluded/);
});
test('calendar month math handles leap year and year rollover',()=>{
 assert.equal(monthEnd('2024-02'),'2024-02-29');
 assert.equal(previous('2027-01'),'2026-12');
});
test('daily increments, missing days, cumulative reset, rolling windows',()=>{
 const x=aggregate([f('2026-10-31','Facebook',10),f('2026-11-30','Facebook',20)],
 [v('2026-11-01','Facebook','impressions_daily',5),v('2026-11-02','Facebook','impressions_daily',0),v('2026-11-30','Facebook','views_7d',100),v('2026-10-31','Facebook','engagements_total',20),v('2026-11-30','Facebook','engagements_total',4)],[],'2026-12-09');
 assert.equal(x.cells['2026-11'].Facebook.impressions.value,5);
 assert.equal(x.cells['2026-11'].Facebook.impressions.complete,false);
 assert.equal(x.cells['2026-11'].Facebook.engagements.value,null);
});
test('views are shown separately from impressions and do not sum rolling windows',()=>{
 const x=aggregate([], [v('2026-12-01','Facebook','views_daily',12),v('2026-12-02','Facebook','views_daily',8),v('2026-12-02','Facebook','views_7d',90)],[],'2026-12-09');
 assert.equal(x.cells['2026-12'].Facebook.views.value,20);
 assert.equal(x.cells['2026-12'].Facebook.views.through,'2026-12-02');
 assert.equal(x.cells['2026-12'].Facebook.impressions.value,null);
 assert.equal(x.cells['2026-12'].Facebook.views.complete,false);
 assert.deepEqual([x.totals['2026-12'].views.covered,x.totals['2026-12'].views.total],[1,1]);
 assert.match(csv(x,['2026-12']),/"Views"/);
});
test('partial totals expose contributing platforms and their different data dates',()=>{
 const x=aggregate([f('2026-11-30','Facebook',100),f('2026-12-10','Facebook',105)],
 [v('2026-12-10','Facebook','views_daily',20),v('2026-12-08','YouTube','views_daily',7),v('2026-12-10','TikTok','views_7d',400)],[],'2026-12-11');
 assert.equal(x.totals['2026-12'].views.value,27);
 assert.equal(x.totals['2026-12'].views.covered,2);
 assert.equal(x.totals['2026-12'].views.total,3);
 assert.equal(x.totals['2026-12'].views.firstThrough,'2026-12-08');
 assert.equal(x.totals['2026-12'].views.lastThrough,'2026-12-10');
 assert.equal(x.cells['2026-12'].TikTok.views.value,null);
});
test('YouTube daily metrics are Pacific-period partial and override rounded lifetime counters',()=>{
 const x=aggregate([f('2026-11-30','YouTube',1000),f('2026-12-09','YouTube',1000)],
 [v('2026-12-01','YouTube','views_daily',20),v('2026-12-01','YouTube','engagements_daily',3),v('2026-12-01','YouTube','followers_gained_daily',2),v('2026-11-30','YouTube','views_total',1000),v('2026-12-09','YouTube','views_total',1000)],[],'2026-12-09');
 assert.equal(x.cells['2026-12'].YouTube.views.value,20);
 assert.equal(x.cells['2026-12'].YouTube.engagements.value,3);
 assert.equal(x.cells['2026-12'].YouTube.followers.value,2);
 assert.equal(x.cells['2026-12'].YouTube.views.complete,false);
 assert.match(x.cells['2026-12'].YouTube.views.note,/Pacific Time/);
 const old=aggregate([], [v('2026-10-31','YouTube','views_total',1000),v('2026-11-30','YouTube','views_total',1100)],[],'2026-12-09');
 assert.equal(old.cells['2026-11'].YouTube.views.value,null);
});
test('comparison guards zero, negative and unavailable denominators',()=>{
 assert.equal(mom(10,0),null);assert.equal(mom(10,-2),null);assert.equal(mom(null,2),null);assert.equal(mom(12,10),20);
});
test('platform scope excludes subsidiaries and CSV contains only selected nonconsecutive months',()=>{
 const x=aggregate([f('2026-10-31','Facebook',10),f('2026-11-30','Facebook',20),f('2026-12-02','Facebook',21),{d:'2026-11-30',a:'Wild Takes',p:'Facebook',f:100}],[],[],'2026-12-09');
 assert.deepEqual(x.platforms,['Facebook']);
 const out=csv(x,['2026-10','2026-12']);assert.match(out,/2026-10/);assert.match(out,/2026-12/);assert.doesNotMatch(out,/2026-11/);
});
test('nonconsecutive selection excludes intervening month',()=>{
 const {selectedTotals}=require('../assets/monthly-performance.js');
 const x=aggregate([f('2026-10-31','Facebook',10),f('2026-11-30','Facebook',15),f('2026-12-02','Facebook',20)],[],[],'2026-12-09');
 assert.equal(selectedTotals(x,['2026-11','2026-12'],'followers').value,10);
 assert.equal(selectedTotals(x,['2026-11'],'followers').value,5);
});
test('Chicago calendar boundary differs from UTC around midnight',()=>{
 const {todayCentral}=require('../assets/monthly-performance.js');
 assert.equal(todayCentral(new Date('2026-12-01T05:30:00Z')),'2026-11-30');
 assert.equal(todayCentral(new Date('2026-12-01T06:30:00Z')),'2026-12-01');
});
test('valid cumulative counter difference is used without summing rolling windows',()=>{
 const x=aggregate([], [v('2026-10-31','Facebook','impressions_total',100),v('2026-11-30','Facebook','impressions_total',140),v('2026-11-20','Facebook','views_7d',999)],[],'2026-12-09');
 assert.equal(x.cells['2026-11'].Facebook.impressions.value,40);
});
test('X interval estimates stay out of headline totals and follow month selection',()=>{
 const metrics=[v('2026-12-14','X/Twitter','views_7d',9000)];
 const x=aggregate([],metrics,[],'2026-12-14');
 assert.equal(x.totals['2026-12'].views.value,null);
 const estimates=[{date:'2026-12-14',impressions_estimate:'40',engagements_estimate:'3',posts_covered:'2'},
                  {date:'2026-11-30',impressions_estimate:'10',engagements_estimate:'1',posts_covered:'1'}];
 assert.deepEqual(xEstimateRows(estimates,['2026-12']).map(r=>r.date),['2026-12-14']);
});
