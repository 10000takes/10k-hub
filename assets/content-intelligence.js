'use strict';

const ciTeams = ['Vikings','Wild','Timberwolves','Twins','Gophers','General Minnesota Sports','Minnesota Culture','General Sports'];
const ciWorkspaces = ['overview','opportunities','competitors','experiments','tools'];
const ciLocalKeys = { experiments:'tk_content_experiments_v1', ideas:'tk_content_ideas_v1' };

function ciReadJSON(value, fallback) {
  try { return JSON.parse(value) ?? fallback; } catch { return fallback; }
}

function ciSafeLink(value) {
  try {
    const url = new URL(value);
    return url.protocol === 'https:' && !url.username && !url.password ? url.href : '';
  } catch { return ''; }
}

function ciNumber(value) {
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

function ciMedian(values) {
  const rows = values.filter(Number.isFinite).sort((a,b)=>a-b);
  const middle = Math.floor(rows.length/2);
  return rows.length ? (rows.length%2 ? rows[middle] : (rows[middle-1]+rows[middle])/2) : null;
}

function ciExperimentMetrics(record) {
  const age = Number(record.window || 24);
  const complete = (record.measurements || []).filter(row=>Number(row.age)===age && ciNumber(row.value)!==null);
  const values = variant=>complete.filter(row=>row.variant===variant).map(row=>row.value);
  const control = values('control'), test = values('test');
  const controlMedian = ciMedian(control), testMedian = ciMedian(test);
  const target = Number(record.sample)||0;
  return {
    control:control.length, test:test.length, controlMedian, testMedian, target,
    lift:controlMedian>0 && testMedian!==null ? (testMedian/controlMedian-1)*100 : null,
    ready:target>=2 && control.length>=target && test.length>=target,
  };
}

function ciExperimentStatus(record) {
  if (record.status==='Archived') return 'Archived';
  if (record.status==='Completed' || record.status==='Reviewed') return 'Completed';
  return 'Active';
}

function ciSyncDiagnostic(report) {
  if (!report) return 'The published competitor snapshot could not be loaded.';
  const accounts = report.accounts || [];
  const expired = accounts.filter(row=>/"error_subcode"\s*:\s*463\b|session has expired|access token.*expired/i.test(row.error||'')).length;
  if (expired && expired===accounts.length) return 'Meta rejected all '+expired+' Instagram requests because the Business Discovery access token expired.';
  if (expired) return expired+' Instagram requests were rejected because the Business Discovery access token expired.';
  if (report.status==='needs_access') return 'Meta Business Discovery credentials or account configuration are missing.';
  return report.coverage_note || 'The competitor collector has not returned eligible posts.';
}

function ciIdeaTeam(row) {
  const tags = [row.team,row.category].map(x=>String(x||'').toLowerCase());
  const team = ciTeams.slice(0,5).find(value=>tags.some(x=>new RegExp('\\b'+value.toLowerCase()+'\\b').test(x)));
  if (team) return team;
  if (tags.some(x=>x.includes('culture'))) return 'Minnesota Culture';
  if (tags.some(x=>x==='general sports')) return 'General Sports';
  return 'General Minnesota Sports';
}

function ciCreativeIdea(row) {
  const team = ciIdeaTeam(row);
  const headline = row.title || '';
  const label = ciTeams.slice(0,5).includes(team) ? team : 'Minnesota sports';
  const idea = (title,format,effort,platforms,hook,execution)=>({ title,format,effort,platforms,hook,execution,team });
  if (/injur|hospital|diagnos|\bdeath\b|\bdied\b|tragic/i.test(headline)) return idea(
    label+' fan roundtable', 'Fan discussion', 'Moderate', ['YouTube','Instagram'],
    'What would you ask the team right now?',
    'Ask two fans what is confirmed and what question they still have. Keep the discussion focused on the team and handle personal details with care.');
  if (/trade|signs?\b|waiv|roster|acquir|draft pick|free agen/i.test(headline)) return idea(
    label+' roster group chat', 'Comedy skit', 'Moderate', ['TikTok','Instagram'],
    'We heard one roster update and somebody already made a parade route.',
    'Play three fans reacting to the same verified roster move: the cap expert, the instant optimist, and the fan who just wants to know when the next game starts.');
  if (/wins?|los[est]|dominates|defeat|final score|victory|comeback|highlights?|game summary|recap/i.test(headline)) return idea(
    label+' postgame group chat', 'Reaction skit', 'Moderate', ['TikTok','Instagram'],
    'The game ended five minutes ago. Why is everyone in the group chat a coach now?',
    'Film three original fan reactions in one room. Use the linked result as context and give each character a different overreaction.');
  if (/preview|vs\.?\s|\bat\b|schedule|matchup|kickoff|odds|picks/i.test(headline)) return idea(
    label+' game-day fan predictions', 'Fan debate', 'Low', ['TikTok','Instagram','X'],
    'Name one thing you’ll swear you saw coming after the game.',
    'Have two creators write a prediction on cards, reveal them together, and invite fans to leave theirs. Bring the cards back in a follow-up after the game.');
  return idea(
    label+' fan pulse check', 'Recurring fan series', 'Low', ['Instagram','TikTok'],
    'Where are we on the scale from Minnesota nice to officially concerned?',
    'Ask creators or fans to pick a spot on a handmade meter in response to the verified development. Open with the funniest original answer and close with a viewer vote.');
}

function ciRecommendedSignals(report) {
  return (report?.recommendations || []).flatMap(row=>{
    const evidence = typeof row.evidence_json==='string' ? ciReadJSON(row.evidence_json,{}) : row.evidence_json || {};
    return ciNumber(evidence.views_growth_uplift_fraction)===null ? [] : [{...row,evidence}];
  }).slice(0,4);
}

function createContentIntelligence({get, escape:esc, format, date, normalizeUrl, postsFromCSV, setPosts, renderPost, ask, loadClipJobs}) {
  const root = get('sec-content-generation');
  const tabs = [...root.querySelectorAll('[data-ci-tab]')];
  const experimentForm = get('ciExperimentForm');
  let current = 'overview', selectedTool = '', currentExperiment = -1;
  let sources = { posts:null, opportunities:null, competitors:null };
  let loaded = false, sourcesPending = null, agentRequested = false, agentRequest = 0;
  let recommendations = null, recommendationStatus = 'idle';
  let opportunityLimit = 5, competitorLimit = 9, clipsInitialized = false;
  let experiments = readStore(ciLocalKeys.experiments, []);
  let ideas = readStore(ciLocalKeys.ideas, {});
  if (!Array.isArray(experiments)) experiments = [];
  if (!ideas || Array.isArray(ideas) || typeof ideas!=='object') ideas = {};

  function readStore(key, fallback) {
    try { return ciReadJSON(localStorage.getItem(key),fallback); } catch { return fallback; }
  }

  function writeStore(key, value) { localStorage.setItem(key,JSON.stringify(value)); }

  function stamp(value, time = false) {
    if (!value) return '—';
    const parsed = new Date(/^\d{4}-\d{2}-\d{2}$/.test(value) ? value+'T12:00:00-06:00' : value);
    return Number.isNaN(parsed.getTime())?'—':new Intl.DateTimeFormat('en-US',{
      timeZone:'America/Chicago',month:'short',day:'numeric',...(time?{hour:'numeric',minute:'2-digit',timeZoneName:'short'}:{year:'numeric'}),
    }).format(parsed);
  }

  function link(href, label) {
    const safe = ciSafeLink(href);
    return safe?'<a href="'+esc(safe)+'" target="_blank" rel="noopener noreferrer">'+esc(label)+'</a>':'';
  }

  function empty(message, action = '') {
    return '<div class="ci-empty">'+esc(message)+(action?' '+action:'')+'</div>';
  }

  function drawer(title, body) {
    get('ciDetailsTitle').textContent = title;
    get('ciDetailsBody').innerHTML = body;
    get('ciDetails').showModal();
  }

  function settings(section) {
    const dialog = get('ciSettings');
    if (!dialog.open) dialog.showModal();
    if (section==='clip') get('ciClipSettings').focus();
    if (section==='diagnostics') get('ciDiagnostics').focus();
  }

  function show(tab, tool = selectedTool) {
    if (!ciWorkspaces.includes(tab)) return;
    current = tab;
    if (tab==='tools') selectedTool = ['clip','analyst','post'].includes(tool)?tool:'';
    for (const button of tabs) {
      const active = button.dataset.ciTab===tab;
      button.setAttribute('aria-selected',active?'true':'false');
      button.tabIndex = active?0:-1;
    }
    for (const pane of root.querySelectorAll('[data-ci-pane]')) pane.hidden = pane.dataset.ciPane!==tab;
    for (const pane of root.querySelectorAll('[data-ci-tool-pane]')) pane.hidden = pane.dataset.ciToolPane!==selectedTool;
    for (const card of root.querySelectorAll('.ci-tool-cards [data-ci-tool]')) card.setAttribute('aria-pressed',String(card.dataset.ciTool===selectedTool));
    renderSelected();
    if (tab==='tools' && selectedTool==='clip' && !clipsInitialized) {
      clipsInitialized = true;
      if (get('clipWorkerToken').value) loadClipJobs();
    }
  }

  function renderSelected() {
    if (current==='overview') renderOverview();
    if (current==='opportunities') renderOpportunities();
    if (current==='competitors') renderCompetitors();
    if (current==='experiments') renderExperiments();
    if (current==='tools' && selectedTool==='post') renderPost();
  }

  function renderHealth() {
    const opportunityTime = sources.opportunities?.status==='ok' ? sources.opportunities.generated_at : null;
    const dates = [opportunityTime,recommendations?.snapshot_as_of,...(sources.posts||[]).map(post=>post.snap)].filter(value=>value && Number.isFinite(Date.parse(value)));
    const latest = dates.sort((a,b)=>Date.parse(b)-Date.parse(a))[0];
    const old = latest && Date.now()-Date.parse(latest)>48*3600000;
    get('contentAgentMeta').textContent = latest?'Latest data · '+stamp(latest,latest.includes('T')):loaded?'No refresh recorded':'Loading sources…';
    const health = get('ciHealth');
    if (!loaded) { health.textContent = ''; return; }
    health.textContent = !latest?'Data unavailable':old?'Refresh overdue':(!sources.posts?.length || !opportunityTime || !sources.competitors?.posts?.length || ['error','disconnected'].includes(recommendationStatus))?'Limited coverage':'Data current';
    health.dataset.health = health.textContent==='Data current'?'good':'limited';
    const competitor = ciSyncDiagnostic(sources.competitors);
    const feeds = [
      ['Owned posts',sources.posts?.length?format(sources.posts.length)+' collected posts':'No readable post snapshot'],
      ['Opportunities',opportunityTime?stamp(opportunityTime,true):'No successful radar snapshot'],
      ['Historical patterns',recommendationStatus==='ready'?recommendations.note || 'Connected':recommendationStatus==='error'?'Worker could not be reached':recommendationStatus==='loading'?'Loading':'Worker connection required'],
      ['Competitor collection',competitor],
      ['Daily PDF','Delivered by email. Secure browser retrieval is unavailable.'],
    ];
    get('ciDiagnosticDetails').innerHTML = '<dl>'+feeds.map(([key,value])=>'<div><dt>'+esc(key)+'</dt><dd>'+esc(value)+'</dd></div>').join('')+'</dl>';
  }

  function localFetch(file, type) {
    return fetch(file,{cache:'no-cache'}).then(response=>{
      if (!response.ok) throw new Error('Published data returned '+response.status);
      return response[type]();
    });
  }

  async function loadPublished() {
    if (sourcesPending) return sourcesPending;
    get('ciRefreshSources').disabled = true;
    sourcesPending = Promise.allSettled([
      localFetch('top_posts.csv','text').then(postsFromCSV),
      localFetch('content-opportunities.json','json'),
      localFetch('competitor-intelligence.json','json'),
    ]).then(([posts,opportunities,competitors])=>{
      sources = {posts:posts.value || null, opportunities:opportunities.value || null, competitors:competitors.value || null};
      setPosts(sources.posts || []);
      loaded = true;
      renderHealth();
      renderSelected();
    }).finally(()=>{ sourcesPending = null; get('ciRefreshSources').disabled = false; });
    return sourcesPending;
  }

  async function refreshRecommendations() {
    const base = normalizeUrl(get('contentAgentUrl').value);
    const request = ++agentRequest;
    agentRequested = true;
    recommendationStatus = base?'loading':'disconnected';
    recommendations = null;
    renderHealth();
    renderSelected();
    if (!base) return;
    try {
      const response = await fetch(base+'/v1/recommendations',{cache:'no-store'});
      if (!response.ok) throw new Error('Worker returned '+response.status);
      const report = await response.json();
      if (request!==agentRequest) return;
      recommendations = report;
      recommendationStatus = 'ready';
    } catch {
      if (request!==agentRequest) return;
      recommendationStatus = 'error';
    }
    renderHealth();
    renderSelected();
  }

  function activate() {
    if (!loaded) loadPublished();
    if (!agentRequested) refreshRecommendations();
  }

  function renderOverview() {
    const signals = ciRecommendedSignals(recommendations);
    get('contentAgentStatus').hidden = signals.length>0;
    const messages = {
      idle:'Loading historical signals…', loading:'Loading historical signals…',
      disconnected:'Connect the historical recommendations Worker in Settings.',
      error:'Historical recommendations are temporarily unavailable. Check the Worker connection in Settings.',
      ready:'No historical pattern met the evidence thresholds in this snapshot.',
    };
    get('contentAgentStatus').textContent = messages[recommendationStatus];
    get('contentAgentResults').innerHTML = signals.map((row,index)=>{
      const e = row.evidence, lift = Math.round(e.views_growth_uplift_fraction*100);
      const ratio = e.median_engagement_growth_comparison>0 && ciNumber(e.median_engagement_growth_cohort)!==null ? e.median_engagement_growth_cohort/e.median_engagement_growth_comparison : null;
      return '<article class="ci-work-card"><span class="ci-meta">'+esc(row.platform)+' · '+esc(row.format)+'</span><h4>'+esc(row.topic)+'</h4>'
        +'<strong class="ci-hero-metric '+(lift<0?'down':'up')+'">'+(lift>0?'+':'')+lift+'%</strong><span class="ci-meta">Median '+format(e.snapshot_window_days||7)+'‑day view growth vs. peers</span>'
        +(ratio!==null?'<div>'+ratio.toFixed(2)+'× median engagement growth</div>':'')
        +'<div class="ci-meta">'+format(e.cohort_posts)+' vs. '+format(e.comparison_posts)+' posts</div>'
        +'<p>Test more '+esc(row.topic)+' content in this format.</p><button type="button" class="alt" data-ci-evidence="'+index+'">View Evidence</button></article>';
    }).join('');
    get('ciRecommendedTests').innerHTML = signals.length?signals.slice(0,3).map((row,index)=>
      '<article class="ci-work-card ci-test-card"><div><h4>Test '+esc(row.topic)+' '+esc(row.format)+'</h4><span class="ci-meta">'+esc(row.platform)+' · Views at 7 days</span></div><button type="button" class="alt" data-ci-recommend="'+index+'">Create</button></article>'
    ).join(''):empty(recommendationStatus==='loading'?'Looking for supported tests…':'Experiment suggestions appear when a historical signal meets the evidence thresholds.');
  }

  function renderEvidence(index) {
    const row = ciRecommendedSignals(recommendations)[index];
    if (!row) return;
    const e = row.evidence;
    const metrics = [
      ['Cohort posts',e.cohort_posts],['Comparison posts',e.comparison_posts],
      ['Median view growth · cohort',e.median_views_growth_cohort],['Median view growth · comparison',e.median_views_growth_comparison],
      ['Median engagement growth · cohort',e.median_engagement_growth_cohort],['Median engagement growth · comparison',e.median_engagement_growth_comparison],
    ];
    const posts = (e.source_posts||[]).map((post,i)=>link(post.url,'Source post '+(i+1))+' <span class="ci-meta">'+esc(stamp(post.posted_at))+(ciNumber(post.views_growth)!==null?' · '+format(post.views_growth)+' view growth':'')+'</span>').join('</li><li>');
    drawer(row.topic+' · '+row.platform,
      '<p>'+esc(row.confidence)+' confidence · '+esc(e.date_range?.from||'—')+' to '+esc(e.date_range?.through||'—')+'</p>'
      +'<p>Compared posts in the same platform and format using snapshot pairs roughly a week apart.</p><dl class="ci-evidence-metrics">'
      +metrics.map(([key,value])=>'<div><dt>'+esc(key)+'</dt><dd>'+(ciNumber(value)===null?'—':format(value))+'</dd></div>').join('')+'</dl>'
      +'<h4>Source posts</h4>'+(posts?'<ul><li>'+posts+'</li></ul>':'<p>No source links in this snapshot.</p>')
      +'<p class="ci-meta">Observational comparison. Topic timing, paid distribution, and audience differences can affect results.</p>');
  }

  function selectOptions(id, label, values) {
    const node = get(id), value = node.value;
    node.innerHTML = '<option value="">'+label+'</option>'+[...new Set(values.filter(Boolean))].map(x=>'<option value="'+esc(x)+'">'+esc(x)+'</option>').join('');
    if (values.includes(value)) node.value = value;
  }

  function opportunityKey(row) { return String(row.id || row.url || ''); }

  function ideaRows() {
    const map = new Map(Object.entries(ideas).map(([key,state])=>[key,state.row]).filter(([,row])=>row));
    for (const row of sources.opportunities?.opportunities || []) map.set(opportunityKey(row),row);
    return map;
  }

  function ideaConcept(row) {
    const creative = ciCreativeIdea(row);
    return [creative.team,creative.format,stamp(row.published_at)].join('|');
  }

  function renderOpportunities() {
    const rows = sources.opportunities?.opportunities || [];
    const category = get('ciOpportunityCategory').value;
    const status = get('ciOpportunityStatus').value;
    const matches = row=>!category || ciIdeaTeam(row)===category;
    const candidates = status==='feed'?rows.filter(row=>!ideas[opportunityKey(row)]):[...ideaRows().values()].filter(row=>ideas[opportunityKey(row)]?.status===status);
    const sorted = candidates.filter(matches).sort((a,b)=>(b.score??-1)-(a.score??-1));
    const seen = new Set(status==='feed'?Object.values(ideas).filter(state=>state.row).map(state=>ideaConcept(state.row)):[]);
    const selected = status==='feed'?sorted.filter(row=>{
      const concept = ideaConcept(row);
      if (seen.has(concept)) return false;
      seen.add(concept);
      return true;
    }):sorted;
    get('opportunityCoverage').textContent = sources.opportunities?.generated_at?'Updated '+stamp(sources.opportunities.generated_at,true):'';
    get('opportunityResults').innerHTML = selected.slice(0,opportunityLimit).map(row=>{
      const key = esc(opportunityKey(row)), creative = ciCreativeIdea(row);
      const actions = status==='feed'?[['saved','Save'],['dismissed','Dismiss']]:status==='saved'?[['created','Mark Created'],['dismissed','Dismiss']]:[['restore','Restore']];
      return '<article class="ci-work-card"><div class="ci-card-line"><span class="ci-meta">'+esc(creative.team)+'</span>'
        +(ciNumber(row.score)!==null?'<span class="ci-score" aria-label="Opportunity score">'+format(row.score)+'/100</span>':'')+'</div>'
        +'<h4>'+esc(creative.title)+'</h4><div class="ci-meta">'+esc(creative.format)+' · '+esc(creative.effort)+' effort · '+esc(creative.platforms.join(', '))+'</div>'
        +'<p>'+esc(creative.execution.split('. ')[0])+'</p><div class="ci-card-actions"><button type="button" class="alt" data-ci-brief="'+key+'">View Creative Brief</button>'
        +actions.map(([value,label])=>'<button type="button" class="alt" data-ci-idea-status="'+value+'" data-ci-idea="'+key+'">'+label+'</button>').join('')+'</div></article>';
    }).join('')||empty(!loaded?'Loading ideas…':status==='feed'&&!sources.opportunities?'The published opportunity feed is unavailable.':status==='feed'?'No new ideas match this filter.':'No '+status+' ideas yet.');
    get('ciOpportunityMore').hidden = selected.length<=opportunityLimit;
    const headlines = rows.filter(matches).sort((a,b)=>Date.parse(b.published_at)-Date.parse(a.published_at)).slice(0,10);
    get('ciHeadlines').innerHTML = headlines.map(row=>'<div><span>'+esc(ciIdeaTeam(row))+'</span><strong>'+(link(row.url,row.title)||esc(row.title))+'</strong><small>'+esc(row.source||'Source unavailable')+' · '+esc(stamp(row.published_at,true))+'</small></div>').join('')
      ||empty(loaded?'No headlines match this filter.':'Loading headlines…');
  }

  function showBrief(key) {
    const row = ideaRows().get(key);
    if (!row) return;
    const creative = ciCreativeIdea(row);
    const score = Object.entries(row.score_breakdown||{}).filter(([,value])=>ciNumber(value)!==null).map(([key,value])=>esc(key.replaceAll('_',' '))+' '+format(value)).join(' · ');
    const related = ciRecommendedSignals(recommendations).filter(signal=>signal.topic.replace(/[^a-z0-9]/gi,'').toLowerCase().includes(creative.team.replace(/[^a-z0-9]/gi,'').toLowerCase()));
    const adaptations = {'TikTok':'Film vertically and open on the funniest moment.','Instagram':'Use a strong first frame and short on-screen captions.','YouTube':'Give each fan a distinct viewpoint and keep the setup short.','X':'Post the question as a poll or share the prediction cards as a graphic.'};
    drawer(creative.title,'<p class="ci-meta">'+esc(creative.format)+' · Creative suggestion</p><h4>Opening hook</h4><p>'+esc(creative.hook)+'</p><h4>Creative execution</h4><p>'
      +esc(creative.execution)+'</p><h4>Why it fits</h4><p>Build the story around recognizable fan behavior and original local humor.</p><h4>Platform adaptations</h4><ul>'
      +creative.platforms.map(platform=>'<li><strong>'+esc(platform)+'</strong> '+esc(adaptations[platform])+'</li>').join('')+'</ul><h4>Source reporting</h4><p>'
      +(link(row.url,row.title)||esc(row.title))+' · '+esc(row.source||'')+'</p><p class="ci-meta">'+esc(row.context_status||'Check the original report before filming.')+'</p>'
      +(score?'<h4>Opportunity score</h4><p>'+score+'</p><p class="ci-meta">The published score ranks the source story for editorial review.</p>':'')+(related.length?'<h4>Related historical signals</h4><p>'+related.map(signal=>esc(signal.topic+' · '+signal.platform)).join(', ')+'</p>':'')
      +'<p class="ci-meta">The source supports the news context. The proposed hook, execution, and effort are editorial estimates.</p>');
  }

  function changeIdea(key, status) {
    const row = ideaRows().get(key);
    if (!row) return;
    const updated = {...ideas};
    if (status==='restore') delete updated[key];
    else updated[key] = {status,row};
    try { writeStore(ciLocalKeys.ideas,updated); ideas = updated; renderOpportunities(); }
    catch { get('opportunityCoverage').textContent = 'This browser could not save the idea status.'; }
  }

  function filteredCompetitors(rows) {
    const platform = get('ciCompetitorPlatform').value, category = get('ciCompetitorCategory').value, account = get('ciCompetitorAccount').value;
    const days = Number(get('ciCompetitorDays').value), sorted = get('ciCompetitorSort').value;
    const interactions = row=>row.likes==null&&row.comments==null ? -1 : (row.likes||0)+(row.comments||0);
    return rows.filter(row=>(!platform||row.platform===platform)&&(!category||row.category===category)&&(!account||row.handle===account)
      &&(!days||Date.parse(row.published_at)>=Date.now()-days*86400000)).sort((a,b)=>sorted==='recent'?Date.parse(b.published_at)-Date.parse(a.published_at)
        :sorted==='interactions'?interactions(b)-interactions(a):(b.relative_to_account_median??-1)-(a.relative_to_account_median??-1));
  }

  function renderCompetitors() {
    const report = sources.competitors;
    const rows = report?.posts || [];
    const directory = sources.opportunities?.competitors?.length?sources.opportunities.competitors:report?.accounts||[];
    get('ciCompetitorControls').hidden = !rows.length;
    selectOptions('ciCompetitorPlatform','All platforms',rows.map(row=>row.platform));
    selectOptions('ciCompetitorCategory','All categories',rows.map(row=>row.category));
    selectOptions('ciCompetitorAccount','All accounts',rows.map(row=>row.handle));
    get('competitorCoverage').textContent = rows.length?'Public likes and comments · '+stamp(report.generated_at,true):'';
    const selected = filteredCompetitors(rows);
    get('competitorPosts').innerHTML = selected.slice(0,competitorLimit).map(row=>{
      const ratio = ciNumber(row.relative_to_account_median);
      const thumbnail = ciSafeLink(row.thumbnail_url);
      const metrics = [['Likes',row.likes],['Comments',row.comments]].filter(([,value])=>ciNumber(value)!==null);
      return '<article class="ci-work-card">'+(thumbnail?'<img class="ci-post-preview" src="'+esc(thumbnail)+'" alt="" loading="lazy" referrerpolicy="no-referrer">':'')
        +'<span class="ci-meta">'+esc(row.platform)+' · '+esc(stamp(row.published_at))+'</span><h4>'+esc(row.handle)+'</h4>'
        +(row.caption?'<p>'+esc(row.caption.length>150?row.caption.slice(0,149)+'…':row.caption)+'</p>':'')
        +'<div class="ci-meta">'+metrics.map(([label,value])=>format(value)+' '+label.toLowerCase()).join(' · ')+'</div>'
        +(ratio!==null?'<strong class="'+(ratio>=1?'up':'down')+'">'+ratio.toFixed(2)+'× account median</strong>':'')
        +'<div class="ci-card-actions">'+link(row.url,'Open Original Post')+'<button type="button" class="alt" data-ci-adapt="'+esc(String(row.id||row.url))+'">Adapt for 10K</button></div></article>';
    }).join('')||empty(!loaded?'Loading competitor posts…':rows.length?'No posts match these filters.':ciSyncDiagnostic(report),
      loaded&&!rows.length?'<button type="button" class="alt" data-ci-settings="diagnostics">View Diagnostics</button>':'');
    get('competitorMore').hidden = selected.length<=competitorLimit;
    get('ciCompetitorDirectory').hidden = !directory.length;
    get('competitorDirectory').innerHTML = directory.map(row=>'<div><span>'+esc(row.platform)+'</span><strong>'+link(row.profile_url,row.handle)+'</strong><small>'+esc(row.category||'')+'</small></div>').join('');
  }

  function adaptCompetitor(id) {
    const report = sources.competitors;
    const row = report?.posts?.find(post=>String(post.id||post.url)===id);
    if (!row) return;
    const signal = report.recommendations?.find(rec=>rec.example_posts?.includes(row.url));
    const formatName = String(row.format||'post');
    drawer('Adapt for 10K', '<p>Use the '+esc(formatName)+' format to ask Minnesota fans a question about a current local rivalry. Open with two original reactions from your own hosts, then ask viewers to pick a side.</p>'
      +(signal?.suggestion?'<h4>Related recurring pattern</h4><p>'+esc(signal.suggestion)+'</p>':'')
      +'<p class="ci-meta">Film original material and write a new hook around a local story. This idea uses public interactions as a discovery signal.</p>'+link(row.url,'Open Original Post'));
  }

  function renderExperiments() {
    const counts = ['Active','Completed','Archived'].map(status=>experiments.filter(row=>ciExperimentStatus(row)===status).length);
    const validated = experiments.filter(row=>row.status==='Completed'&&row.result==='Supported'&&ciExperimentMetrics(row).ready).length;
    get('ciExperimentStats').innerHTML = [['Active',counts[0]],['Completed',counts[1]],['Supported findings',validated]]
      .map(([label,value])=>'<article class="ci-work-card ci-summary-card"><strong>'+format(value)+'</strong><span>'+esc(label)+'</span></article>').join('');
    const view = get('ciExperimentView').value;
    get('ciExperiments').innerHTML = experiments.map((row,index)=>{
      if (ciExperimentStatus(row)!==view) return '';
      const metrics = ciExperimentMetrics(row);
      return '<article class="ci-work-card"><div class="ci-card-line"><span class="ci-meta">'+esc([row.platform,row.format].filter(Boolean).join(' · '))+'</span><span class="ci-meta">'
        +esc(row.status==='Reviewed'?'Completed':row.status || 'Planned')+'</span></div><h4>'+esc(row.name)+'</h4><p>'+esc(row.hypothesis)+'</p>'
        +'<div class="ci-meta">'+esc(row.metric || 'Success metric not set')+' · '+esc(row.window==='168'?'7-day':'24-hour')+' window</div>'
        +'<div class="ci-meta">Control '+metrics.control+(metrics.target?'/'+metrics.target:'')+' · Test '+metrics.test+(metrics.target?'/'+metrics.target:'')+'</div>'
        +(metrics.controlMedian!==null && metrics.testMedian!==null?'<p>Median '+format(metrics.testMedian)+' test vs. '+format(metrics.controlMedian)+' control'
          +(metrics.lift!==null?' · '+(metrics.lift>0?'+':'')+Math.round(metrics.lift)+'%':'')+'</p>':'')
        +(row.result || row.outcome?'<p><strong>'+esc(row.result||'Result notes')+'</strong>'+(row.outcome?' · '+esc(row.outcome):'')+'</p>':'')
        +'<button type="button" class="alt" data-ci-edit-exp="'+index+'">Open Experiment</button></article>';
    }).join('') || empty('No '+view.toLowerCase()+' experiments.');
  }

  function addMeasurement(measurement = {}) {
    const row = document.createElement('div');
    row.className = 'ci-measure-row';
    row.innerHTML = '<label>Variant<select name="measure_variant"><option value="control">Control</option><option value="test">Test</option></select></label>'
      +'<label>Published post URL<input name="measure_url" type="url" placeholder="https://…" required></label>'
      +'<label>Post age<select name="measure_age"><option value="24">24 hours</option><option value="168">7 days</option></select></label>'
      +'<label>Metric value<input name="measure_value" type="number" min="0" step="any" required></label>'
      +'<button type="button" class="alt" data-ci-remove-measure>Remove</button>';
    row.querySelector('[name="measure_variant"]').value = measurement.variant==='test'?'test':'control';
    row.querySelector('[name="measure_url"]').value = measurement.url||'';
    row.querySelector('[name="measure_age"]').value = String(measurement.age||experimentForm.elements.window.value||'24');
    row.querySelector('[name="measure_value"]').value = measurement.value ?? '';
    get('ciMeasureRows').append(row);
  }

  function editExperiment(index, signal) {
    show('experiments');
    currentExperiment = index;
    const record = experiments[index] || (signal ? {
      name:'Test '+signal.topic+' '+signal.format,platform:signal.platform,format:signal.format,variable:'Topic',
      hypothesis:signal.topic+' posts in this format will earn more views over seven days than matched control posts.',
      control:'Comparable topic in the same format',variant:signal.topic,metric:'Views',window:'168',
    } : {});
    experimentForm.reset();
    for (const key of ['name','platform','format','hypothesis','variable','control','variant','metric','sample','window','date','status','result','outcome']) {
      if (record[key]!=null) experimentForm.elements.namedItem(key).value = key==='status'&&record[key]==='Reviewed'?'Completed':record[key];
    }
    if (!experimentForm.elements.platform.value) {
      const platform = String(record.platform||'').replace(/^X$/,'X/Twitter');
      if (platform) experimentForm.elements.platform.add(new Option(platform,platform));
      experimentForm.elements.platform.value = platform || 'Instagram';
    }
    if (!record.date) experimentForm.elements.date.value = date();
    get('ciMeasureRows').replaceChildren();
    for (const measurement of record.measurements || []) addMeasurement(measurement);
    get('ciExperimentError').textContent = '';
    get('ciExperimentHeading').textContent = index>=0?'Edit Experiment':'New Experiment';
    get('ciExperimentDialog').showModal();
  }

  function saveExperiment(event) {
    event.preventDefault();
    const raw = Object.fromEntries([...new FormData(experimentForm)].filter(([key])=>!key.startsWith('measure_')));
    const prior = experiments[currentExperiment];
    const record = {...prior,...raw,created_at:prior?.created_at||new Date().toISOString(),measurements:[]};
    const seen = new Set();
    for (const row of get('ciMeasureRows').children) {
      const read = field=>row.querySelector('[name="measure_'+field+'"]').value;
      const url = ciSafeLink(read('url'));
      const key = url && new URL(url).origin+new URL(url).pathname.replace(/\/$/,'');
      if (!url || seen.has(key)) {
        get('ciExperimentError').textContent = 'Use a distinct HTTPS published post URL for each measurement.';
        return;
      }
      seen.add(key);
      record.measurements.push({url,variant:read('variant'),age:Number(read('age')),value:Number(read('value'))});
    }
    if (record.status==='Completed' && record.result==='Supported' && (!ciExperimentMetrics(record).ready || !record.outcome.trim())) {
      get('ciExperimentError').textContent = 'Record the planned measurements for both variants and document the result, or choose Inconclusive.';
      return;
    }
    const updated = experiments.slice();
    if (currentExperiment<0) updated.unshift(record); else updated[currentExperiment] = record;
    try { writeStore(ciLocalKeys.experiments,updated); }
    catch { get('ciExperimentError').textContent = 'This browser could not save the experiment.'; return; }
    experiments = updated;
    get('ciExperimentView').value = ciExperimentStatus(record);
    get('ciExperimentDialog').close();
    renderExperiments();
  }

  function exportExperiments() {
    const objectUrl = URL.createObjectURL(new Blob([JSON.stringify({version:1,experiments},null,2)],{type:'application/json'}));
    const download = document.createElement('a');
    download.href = objectUrl;
    download.download = '10k-hub-experiments.json';
    download.click();
    setTimeout(()=>URL.revokeObjectURL(objectUrl),1000);
  }

  async function importExperiments(event) {
    const file = event.target.files?.[0];
    if (!file) return;
    const notice = get('ciExperimentNotice');
    try {
      if (file.size>2_000_000) throw new Error('Experiment exports must be smaller than 2 MB.');
      const input = JSON.parse(await file.text());
      const rows = Array.isArray(input)?input:input.experiments;
      if (!Array.isArray(rows) || !rows.every(row=>row && typeof row.name==='string' && typeof row.hypothesis==='string' &&
        (!row.measurements || (Array.isArray(row.measurements) && row.measurements.every(m=>m && ['control','test'].includes(m.variant) && [24,168].includes(Number(m.age)) && ciNumber(m.value)!==null && ciSafeLink(m.url)))))) {
        throw new Error('Choose a valid 10K Hub experiment export.');
      }
      const key = row=>JSON.stringify([row.name,row.platform,row.date,row.created_at||'']);
      const merged = new Map(experiments.map(row=>[key(row),row]));
      const previous = merged.size;
      for (const row of rows) if (!merged.has(key(row))) merged.set(key(row),row);
      const updated = [...merged.values()];
      writeStore(ciLocalKeys.experiments,updated);
      experiments = updated;
      notice.textContent = 'Imported '+(merged.size-previous)+' experiment(s) into this browser.';
      renderExperiments();
    } catch (error) {
      notice.textContent = error.message;
    } finally { event.target.value = ''; }
  }

  selectOptions('ciOpportunityCategory','All teams',ciTeams);
  for (const button of tabs) button.onclick = ()=>show(button.dataset.ciTab);
  root.querySelector('.ci-workspace-nav').addEventListener('keydown',event=>{
    const index = tabs.indexOf(event.target);
    if (index<0 || !['ArrowRight','ArrowLeft','Home','End'].includes(event.key)) return;
    const next = event.key==='Home'?0:event.key==='End'?tabs.length-1:(index+(event.key==='ArrowRight'?1:-1)+tabs.length)%tabs.length;
    event.preventDefault();
    tabs[next].click();
    tabs[next].focus();
  });
  root.addEventListener('click',event=>{
    const button = event.target.closest('button');
    if (!button) return;
    const key = button.dataset;
    if ('ciOpen' in key) {
      const wasShortcut = !button.closest('.ci-tool-cards');
      show(key.ciOpen,key.ciTool);
      if (wasShortcut) get('ci-tab-'+key.ciOpen).focus();
    } else if ('ciSettings' in key) settings(key.ciSettings);
    else if ('ciClose' in key) button.closest('dialog').close();
    else if ('ciEvidence' in key) renderEvidence(Number(key.ciEvidence));
    else if ('ciRecommend' in key) editExperiment(-1,ciRecommendedSignals(recommendations)[Number(key.ciRecommend)]);
    else if ('ciBrief' in key) showBrief(key.ciBrief);
    else if ('ciIdeaStatus' in key) changeIdea(key.ciIdea,key.ciIdeaStatus);
    else if ('ciAdapt' in key) adaptCompetitor(key.ciAdapt);
    else if ('ciNew' in key) editExperiment(-1);
    else if ('ciEditExp' in key) editExperiment(Number(key.ciEditExp));
    else if ('ciRemoveMeasure' in key) button.closest('.ci-measure-row').remove();
    else if ('ciQuestion' in key) {
      get('ciQuestion').value = key.ciQuestion;
      get('ciQuestionForm').requestSubmit();
    }
  });
  for (const dialog of root.querySelectorAll('dialog')) dialog.addEventListener('click',event=>{if (event.target===dialog) dialog.close();});
  for (const id of ['ciOpportunityCategory','ciOpportunityStatus']) get(id).onchange = ()=>{opportunityLimit = 5;renderOpportunities();};
  get('ciOpportunityMore').onclick = ()=>{opportunityLimit+=5;renderOpportunities();};
  for (const id of ['ciCompetitorPlatform','ciCompetitorCategory','ciCompetitorAccount','ciCompetitorDays','ciCompetitorSort']) {
    get(id).onchange = ()=>{competitorLimit = 9;renderCompetitors();};
  }
  get('competitorMore').onclick = ()=>{competitorLimit+=9;renderCompetitors();};
  get('ciExperimentView').onchange = renderExperiments;
  get('ciExperimentExport').onclick = exportExperiments;
  get('ciExperimentImport').onchange = importExperiments;
  get('ciAddMeasure').onclick = ()=>addMeasurement();
  experimentForm.onsubmit = saveExperiment;
  get('ciToolRefreshJobs').onclick = loadClipJobs;
  get('ciPostSearch').oninput = renderPost;
  get('ciPostSelect').onchange = renderPost;
  get('ciQuestionForm').onsubmit = event=>{
    event.preventDefault();
    get('ciQuestionAnswer').innerHTML = ask(get('ciQuestion').value.trim());
  };
  const questions = ['Best formats over the last 30 days','Which topics perform best on TikTok?','Which Instagram Reels were above normal?',
    'What should we experiment with next?','Which topics work across platforms?','Which concepts are most repeatable?'];
  get('ciQuestions').innerHTML = questions.map(question=>'<button class="alt" type="button" data-ci-question="'+esc(question)+'">'+esc(question)+'</button>').join('');
  get('ciRefreshSources').onclick = loadPublished;
  get('refreshContentAgent').onclick = refreshRecommendations;
  get('connectContentAgent').onclick = ()=>{
    const base = normalizeUrl(get('contentAgentUrl').value);
    if (!base) { get('contentAgentUrl').setCustomValidity('Enter a valid HTTPS Worker URL.');get('contentAgentUrl').reportValidity();return; }
    try { localStorage.setItem('tk_content_agent_url_v1',base); } catch {}
    get('contentAgentUrl').value = base;
    refreshRecommendations();
  };
  get('contentAgentUrl').oninput = ()=>get('contentAgentUrl').setCustomValidity('');
  get('ciForgetRecommendations').onclick = ()=>{
    try { localStorage.removeItem('tk_content_agent_url_v1'); } catch {}
    get('contentAgentUrl').value = '';
    refreshRecommendations();
  };
  return { activate };
}
