const pipelineStatuses = {
  replied: 'Replied',
  overdue: 'Overdue',
  today: 'Due Today',
  awaiting: 'Awaiting Reply',
  unscheduled: 'No Follow-Up Scheduled',
};
const pipelinePages = [10, 25, 50];
const pipelineDateFormatter = new Intl.DateTimeFormat('en-US', {
  timeZone: 'America/Chicago', month: 'short', day: 'numeric', year: 'numeric',
});

function parsePipelineList(value) {
  if (Array.isArray(value)) return value;
  try {
    const parsed = JSON.parse(value);
    return Array.isArray(parsed) ? parsed : [];
  } catch { return []; }
}

function pipelineGmailRecipient(value) {
  try {
    const message = JSON.parse(value);
    const ownAddresses = new Set(['partnerships@10ktakesmn.com',String(message?.from || '').trim().toLowerCase()]);
    return parsePipelineList(message?.to).filter(email=>typeof email==='string').map(email=>email.trim())
      .find(email=>/^[^\s@]+@[^\s@]+$/.test(email)&&!ownAddresses.has(email.toLowerCase())) || '';
  } catch { return ''; }
}

function pipelineWork(record, data, today) {
  const contacts = parsePipelineList(record.pipeline_contacts).filter(contact=>contact?.name || contact?.email);
  if (!contacts.length && (data.primary_contact || data.contact_email)) {
    contacts.push({ name: data.primary_contact, email: data.contact_email });
  }
  const outreachRecipient = contacts.length ? '' : pipelineGmailRecipient(record.gmail_last_sent_recipients);
  const tasks = parsePipelineList(record.pipeline_tasks);
  const manualDate = record.next_follow_up || data.next_follow_up || '';
  const last = [record.last_contact || data.last_contact, record.gmail_last_sent_at, record.resend_last_sent_at, record.manual_last_contact_at]
    .filter(value => Number.isFinite(Date.parse(value))).sort((a,b)=>Date.parse(b)-Date.parse(a))[0] || '';
  const staleManualDate = manualDate && last && manualDate < last.slice(0,10) ? manualDate : '';
  const next = [staleManualDate ? '' : manualDate, ...tasks.map(task => task.due_at)].filter(Boolean).sort()[0] || '';
  const replied = Boolean(record.gmail_last_reply_at && (!last || Date.parse(record.gmail_last_reply_at) > Date.parse(last)));
  const work = { contacts, outreachRecipient, tasks, manualDate: staleManualDate ? '' : manualDate, staleManualDate, next, last };
  if (record.stage === 'Not Now') return { ...work, status: '', priority: 5 };
  if (replied) return { ...work, status: 'replied', priority: 0 };
  if (next && next < today) return { ...work, status: 'overdue', priority: 1 };
  if (next === today) return { ...work, status: 'today', priority: 2 };
  return { ...work, status: next && last ? 'awaiting' : next ? '' : 'unscheduled', priority: next ? 3 : 4 };
}

function pipelineMatches(item, { query, industry, source, stage }) {
  return (!industry || item.record.industry === industry)
    && (!source || item.data.lead_source === source)
    && (!stage || item.stage === stage)
    && (!query || [item.name, item.outreachRecipient, ...item.contacts.flatMap(contact => [contact.name, contact.email])]
      .some(value => String(value || '').toLowerCase().includes(query)));
}

function comparePipelineRows(a, b, key, direction) {
  if (key === 'attention') return a.priority - b.priority || comparePipelineRows(a, b, 'next', 1);
  const x = a[key], y = b[key];
  const blankX = x == null || x === '', blankY = y == null || y === '';
  if (blankX !== blankY) return blankX ? 1 : -1;
  const order = typeof x === 'number' && typeof y === 'number' ? x - y : String(x || '').localeCompare(String(y || ''));
  return direction * order || a.name.localeCompare(b.name) || a.record.id.localeCompare(b.record.id);
}

function paginatePipeline(items, page, size) {
  const count = items.length;
  const pages = Math.max(1, Math.ceil(count / size));
  const current = Math.max(1, Math.min(page, pages));
  const offset = (current - 1) * size;
  return { current, pages, first: count ? offset + 1 : 0, last: Math.min(offset + size, count), items: items.slice(offset, offset + size) };
}

function createSalesPipeline({ get, stages, date, name, data, stage, money, escape: esc, request, edit, move, promote, reload }) {
  const root = get('salesLeadBoard');
  const drawer = get('salesPipelineDrawer');
  const menu = get('salesPipelineMenu');
  const controls = { query: get('salesLeadSearch'), industry: get('salesLeadIndustryFilter'), source: get('salesLeadSourceFilter'), stage: get('salesLeadStageFilter'), status: get('salesPipelineStatus'), sort: get('salesLeadSort'), size: get('salesPipelineSize') };
  const storageKey = 'tk_sales_pipeline_preferences_v1';
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem(storageKey)) || {}; } catch {}
  const opened = new Map(stages.filter(label=>typeof saved.open?.[label]==='boolean').map(label=>[label,saved.open[label]]));
  let contactedAvailable = false;
  const pages = new Map();
  const columnSort = new Map();
  let size = pipelinePages.includes(saved.size) ? saved.size : 10;
  let records = [];
  let items = new Map();
  let drawerId = '';
  let drawerRevision = '';
  let drawerBusy = false;
  let menuId = '';
  let returnFocus = null;
  controls.size.value = String(size);
  controls.status.insertAdjacentHTML('beforeend', Object.entries(pipelineStatuses).map(([key, label]) => '<option value="'+key+'">'+label+'</option>').join(''));

  function remember() {
    try { localStorage.setItem(storageKey, JSON.stringify({ size, open: Object.fromEntries(opened) })); } catch {}
  }

  function formatDate(value) {
    if (!value) return '—';
    const instant = new Date(value.length === 10 ? value+'T12:00:00Z' : value);
    return Number.isNaN(instant.getTime()) ? '—' : pipelineDateFormatter.format(instant);
  }

  function updateOptions(select, label, values) {
    const previous = select.value;
    const options = [...new Set(values.filter(Boolean))].sort((a,b)=>a.localeCompare(b));
    select.innerHTML = '<option value="">'+label+'</option>'+options.map(value=>'<option>'+esc(value)+'</option>').join('');
    if (options.includes(previous)) select.value = previous;
  }

  function row(item, label) {
    const { record, name, contact, next, last, status, value, data } = item;
    const id = esc(record.id);
    const company = '<th scope="row"><button type="button" class="pipeline-company" data-pipeline-open="'+id+'">'+esc(name)+'</button>'
      +(record.industry ? '<small>'+esc(record.industry)+'</small>' : '')+'</th>';
    const pipelineStatus = status ? '<span class="pipeline-status" data-status="'+status+'">'+pipelineStatuses[status]+'</span>' : '—';
    const deal = value > 0 ? esc(money(value)) : '—';
    const contactCell = '<td>'+esc(contact || '—')+(item.outreachRecipient?'<small class="sales-note">Gmail recipient</small>':'')+'</td>';
    let middle;
    if (label === 'Closed') middle = contactCell+'<td>'+esc(data.pipeline_outcome || '—')+'</td><td>'+deal+'</td>';
    else if (label === 'Proposal Sent') middle = contactCell+'<td>'+deal+'</td><td>'+esc(formatDate(next))+'</td><td>'+pipelineStatus+'</td>';
    else middle = contactCell+'<td>'+esc(formatDate(last))+'</td><td>'+esc(formatDate(next))+'</td><td>'+pipelineStatus+'</td>';
    return '<tr data-pipeline-row="'+id+'">'+company+middle+'<td class="pipeline-row-actions"><button type="button" class="pipeline-more" data-pipeline-more="'+id+'" aria-haspopup="true" aria-controls="salesPipelineMenu" aria-expanded="false" aria-label="Actions for '+esc(name)+'">⋯</button></td></tr>';
  }

  const layouts = {
    Contacted: [['name','Company'],['contact','Contact'],['last','Last Outreach'],['next','Next Follow-Up'],['priority','Status']],
    'In Discussion': [['name','Company'],['contact','Contact'],['last','Last Outreach'],['next','Next Follow-Up'],['priority','Status']],
    'Not Now': [['name','Company'],['contact','Contact'],['last','Last Outreach'],['next','Revisit Date'],['priority','Status']],
    'Proposal Sent': [['name','Company'],['contact','Contact'],['value','Opportunity value'],['next','Next Follow-Up'],['priority','Status']],
    Closed: [['name','Company'],['contact','Contact'],['outcome','Outcome'],['value','Opportunity value']],
  };

  function stageSection(label, list, quickCounts) {
    const key = stages.indexOf(label);
    const sorting = columnSort.get(label) || globalSorting();
    const sortKey = sorting[0] === 'attention' ? 'priority' : sorting[0];
    const direction = sorting[1];
    const sorted = [...list].sort((a,b)=>comparePipelineRows(a,b,...sorting));
    const result = paginatePipeline(sorted, pages.get(label) || 1, size);
    pages.set(label, result.current);
    const columns = layouts[label].map(([field, title]) => {
      const active = sortKey === field;
      const aria = active ? ' aria-sort="'+(direction === 1 ? 'ascending' : 'descending')+'"' : '';
      return '<th scope="col"'+aria+'><button type="button" data-pipeline-sort="'+field+'">'+title+(active ? (direction === 1 ? ' ↑' : ' ↓') : '')+'</button></th>';
    }).join('');
    const filters = label === 'Contacted' ? '<div class="pipeline-quick" role="group" aria-label="Contacted status filters">'
      +[['','All'],...Object.entries(pipelineStatuses).filter(([key])=>key!=='replied')].map(([key, text])=>'<button type="button" data-pipeline-filter="'+key+'" aria-pressed="'+(controls.status.value===key)+'">'+text+' <span>'+quickCounts[key]+'</span></button>').join('')+'</div>' : '';
    const table = result.items.length ? '<div class="pipeline-table-scroll" role="region" aria-label="'+label+' companies" tabindex="0"><table class="pipeline-table"><thead><tr>'+columns+'<th scope="col" class="pipeline-row-actions">Actions</th></tr></thead><tbody>'+result.items.map(item=>row(item,label)).join('')+'</tbody></table></div>' : '<p class="pipeline-empty">No companies match.</p>';
    const pager = list.length ? '<div class="pipeline-pagination"><span role="status">'+result.first+'–'+result.last+' of '+list.length+' companies</span><div><button type="button" data-pipeline-page="-1" '+(result.current===1?'disabled':'')+'>Previous</button><button type="button" data-pipeline-page="1" '+(result.current===result.pages?'disabled':'')+'>Next</button></div></div>' : '';
    const value = totalValue(list);
    const isOpen = opened.get(label) ?? (label==='Contacted' && contactedAvailable);
    return '<details class="pipeline-section" data-pipeline-stage="'+key+'"'+(isOpen?' open':'')+'><summary id="pipeline-stage-'+key+'"><strong>'+label+'</strong><span>'+companyCount(list.length)+'</span>'+(value?'<span class="pipeline-value">'+esc(money(value))+'</span>':'')+'</summary>'+filters+table+pager+'</details>';
  }

  function totalValue(list) {
    return list.reduce((total,item)=>total+item.value,0);
  }

  function companyCount(count) {
    return count+(count===1?' company':' companies');
  }

  function globalSorting() {
    const key = controls.sort.value;
    return [key, key === 'last' || key === 'value' ? -1 : 1];
  }

  function render(nextRecords = records, restoreControl = null) {
    const scrollPositions = new Map([...root.querySelectorAll('.pipeline-table-scroll')].map(node=>[node.closest('[data-pipeline-stage]').dataset.pipelineStage,node.scrollLeft]));
    records = nextRecords;
    const today = date();
    items = new Map(records.map(record=>{
      const details = data(record);
      const work = pipelineWork(record,details,today);
      const contact = work.contacts[0];
      return [record.id,{ record, data: details, name: name(record), stage: stage(record), ...work,
        contact: contact?.name || contact?.email || work.outreachRecipient, source: details.lead_source || '',
        value: Number(record.total_value) || 0, outcome: details.pipeline_outcome || '' }];
    }));
    updateOptions(controls.industry,'All industries',records.map(record=>record.industry));
    updateOptions(controls.source,'All sources',records.map(record=>data(record).lead_source));
    const filters = { query: controls.query.value.trim().toLowerCase(), industry: controls.industry.value, source: controls.source.value, stage: controls.stage.value };
    const all = [...items.values()].filter(item=>pipelineMatches(item,filters));
    const contacted = all.filter(item=>item.stage==='Contacted');
    contactedAvailable = [...items.values()].some(item=>item.stage==='Contacted');
    const quickCounts = { '': contacted.length };
    for (const key of Object.keys(pipelineStatuses)) quickCounts[key] = contacted.filter(item=>item.status===key).length;
    const visible = controls.status.value ? all.filter(item=>item.status===controls.status.value) : all;
    const groups = stages.map(label=>visible.filter(item=>item.stage===label));
    get('salesPipelineSummary').innerHTML = groups.map((list,index)=>{
      const value = totalValue(list);
      return '<button type="button" class="pipeline-summary-card" data-pipeline-jump="'+index+'" aria-controls="pipeline-stage-'+index+'"><strong>'+stages[index]+'</strong><span>'+companyCount(list.length)+'</span>'+(value?'<span class="pipeline-value">'+esc(money(value))+'</span>':'')+'</button>';
    }).join('');
    if (menu.matches(':popover-open')) menu.hidePopover();
    root.innerHTML = groups.map((list,index)=>stageSection(stages[index],list,quickCounts)).join('');
    for (const table of root.querySelectorAll('.pipeline-table-scroll')) table.scrollLeft = scrollPositions.get(table.closest('[data-pipeline-stage]').dataset.pipelineStage) || 0;
    if (restoreControl) {
      const section = root.querySelector('[data-pipeline-stage="'+restoreControl.stage+'"]');
      const target = section?.querySelector(restoreControl.selector);
      (target && !target.disabled ? target : section?.querySelector('summary'))?.focus({preventScroll:true});
    }
    if (drawer.open && drawerId && !drawerBusy) {
      const item = items.get(drawerId);
      if (!item) drawer.close();
      else if (JSON.stringify(item) !== drawerRevision) drawDrawer(item);
    }
  }

  function openMenu(button) {
    const item = items.get(button.dataset.pipelineMore);
    if (!item) return;
    const wasOpen = menu.matches(':popover-open');
    const sameRow = menuId === item.record.id;
    if (wasOpen) menu.hidePopover();
    if (wasOpen && sameRow) return;
    menuId = item.record.id;
    const options = [['view','View company'],['edit','Edit company'],['history','View communication history']];
    options.push(['follow','Manage follow-up']);
    options.splice(2,0,item.record.entity_type==='lead'?['stage','Change pipeline stage']:['promote','Manage as lead']);
    menu.innerHTML = options.map(([key,label])=>'<button type="button" data-pipeline-action="'+key+'">'+label+'</button>').join('');
    menu.showPopover({source:button});
    const bounds = button.getBoundingClientRect();
    menu.style.left = Math.max(8,Math.min(bounds.right-menu.offsetWidth,window.innerWidth-menu.offsetWidth-8))+'px';
    menu.style.top = (bounds.bottom+menu.offsetHeight+8 <= window.innerHeight ? bounds.bottom+4 : Math.max(8,bounds.top-menu.offsetHeight-4))+'px';
    button.setAttribute('aria-expanded','true');
    menu.querySelector('button').focus();
  }

  function detail(label, value) {
    return '<div><dt>'+label+'</dt><dd>'+esc(value || '—')+'</dd></div>';
  }

  function drawDrawer(item) {
    drawerRevision = JSON.stringify(item);
    const { record, data, name, stage, contacts, tasks, manualDate, staleManualDate, last, next, value } = item;
    const lead = record.entity_type==='lead';
    get('salesPipelineDrawerTitle').textContent = name;
    get('salesPipelineDrawerIndustry').textContent = record.industry || '';
    const editButton = '<button type="button" class="alt" data-drawer-action="edit">Edit company</button>';
    const stageControl = lead ? '<label class="pipeline-stage-control">Pipeline stage<select id="salesPipelineDrawerStage">'
      +stages.map(label=>'<option'+(label===stage?' selected':'')+'>'+label+'</option>').join('')+'</select></label>'
      : '<span class="pipeline-drawer-stage">'+esc(stage)+'</span><button type="button" class="alt" data-drawer-action="promote">Manage as lead</button>';
    const probability = Number(record.probability);
    const details = detail('Last outreach',formatDate(last))+detail('Next follow-up',formatDate(next))
      +(item.outreachRecipient?detail('Gmail outreach recipient',item.outreachRecipient):'')
      +((value>0||stage==='Proposal Sent') ? detail('Opportunity value',value>0?money(value):'')+detail('Probability',probability>0?probability+'%':'') : '')
      +detail('Website',record.pipeline_website || data.website)+detail('Location',data.location);
    const contactList = contacts.length ? '<ul class="pipeline-detail-list">'+contacts.map(person=>'<li><strong>'+esc(person.name||person.email||'—')+'</strong>'
      +[person.title,person.role,person.email].filter(Boolean).map(value=>'<small>'+esc(value)+'</small>').join('')+'</li>').join('')+'</ul>' : '<p class="sales-note">—</p>';
    const taskList = tasks.length ? '<ul class="pipeline-detail-list">'+tasks.map(task=>'<li><strong>'+esc(task.title)+'</strong><small>'+esc(formatDate(task.due_at))+'</small>'
      +(task.notes?'<p>'+esc(task.notes)+'</p>':'')
      +'<form class="pipeline-task-form" data-pipeline-task="'+esc(task.id)+'"><label><span>Due date</span><input required type="date" value="'+esc(task.due_at)+'"></label><button class="alt" type="submit">Reschedule</button><button class="alt" type="button" data-drawer-action="complete">Complete</button></form></li>').join('')+'</ul>' : '<p class="sales-note">No open follow-up tasks.</p>';
    get('salesPipelineDrawerBody').innerHTML = '<div class="pipeline-drawer-controls">'+stageControl+editButton+'</div><dl class="pipeline-facts">'+details+'</dl>'
      +(data.company_description?'<section><h4>Company information</h4><p>'+esc(data.company_description)+'</p></section>':'')
      +'<section><h4>Associated contacts</h4>'+contactList+'</section>'
      +'<section id="salesPipelineFollowUp" tabindex="-1"><h4>Follow-up</h4>'
      +(staleManualDate?'<p class="sales-note">The saved follow-up date ('+esc(formatDate(staleManualDate))+') predates the latest contact. Choose a new date if another follow-up is needed.</p>':'')
      +(lead?'<form class="pipeline-task-form" id="salesPipelineManualFollow"><label><span>Lead follow-up date</span><input type="date" value="'+esc(manualDate)+'"></label><button class="alt" type="submit">Save date</button></form>':'')
      +taskList+(record.pipeline_company_id?'<form class="pipeline-entry-form" id="salesPipelineAddTask"><strong>Add follow-up task</strong><label>What needs doing?<input name="title" required maxlength="240" placeholder="Call the new contact"></label><label>Due date<input name="due_at" type="date" required></label><label>Details<textarea name="notes" maxlength="2000" rows="2" placeholder="Optional context"></textarea></label><button class="alt" type="submit">Add task</button></form>':'<p class="sales-note">Link this record to a company before adding a task.</p>')+'</section>'
      +'<section id="salesPipelineHistory" tabindex="-1"><h4>Communications</h4><div id="salesPipelineMessages" class="pipeline-messages"></div>'
      +'<form class="pipeline-entry-form" id="salesPipelineManualCommunication"><strong>Log communication outside Partnerships Gmail</strong><label>Channel<select name="channel"><option value="text">Text</option><option value="email">Other email inbox</option><option value="in_person">In person</option><option value="phone">Phone</option><option value="other">Other</option></select></label><label>Direction<select name="direction"><option value="sent">We contacted them</option><option value="received">They contacted us</option></select></label><label>Date<input name="date" type="date" required value="'+esc(date())+'"></label><label>What happened?<textarea name="summary" required maxlength="1000" rows="3" placeholder="Summarize the conversation and any agreed next step"></textarea></label><button class="alt" type="submit">Save communication</button></form></section>'
      +'<section><h4>Notes</h4><p>'+esc(data.notes || '—')+'</p></section>';
    get('salesPipelineMessages').textContent = 'Loading communications…';
    loadMessages(record.id,get('salesPipelineMessages'));
  }

  async function loadMessages(id,target) {
    try {
      const [result,activities] = await Promise.all([
        request('/v1/sales/gmail/communications?record_id='+encodeURIComponent(id)),
        request('/v1/sales/activities?record_id='+encodeURIComponent(id)),
      ]);
      const manual = (activities.activities||[]).filter(activity=>String(activity.activity_type).startsWith('manual_'));
      const entries = [
        ...(result.communications||[]).map(message=>({ at:message.occurred_at,html:'<li><strong>'+esc(message.subject||'(no subject)')+'</strong><small>'+esc((message.provider==='gmail'?(message.message_kind==='delivery_failure'?'Gmail · delivery failed':'Gmail'):'Resend')+' · '+message.direction+' · '+formatDate(message.occurred_at))+'</small>'+'<small>'+esc([message.from_email,...parsePipelineList(message.to_emails_json)].filter(Boolean).join(' · '))+'</small></li>' })),
        ...manual.map(activity=>({ at:activity.occurred_at,html:'<li><strong>'+esc(activity.summary)+'</strong><small>'+esc(activity.activity_type.replace(/^manual_/,'').replaceAll('_',' ')+' · '+formatDate(activity.occurred_at))+'</small></li>' })),
      ].sort((a,b)=>String(b.at).localeCompare(String(a.at)));
      target.innerHTML = entries.length ? '<ul class="pipeline-detail-list">'+entries.map(entry=>entry.html).join('')+'</ul>' : 'No communications logged yet.';
    } catch (error) { target.textContent = error.message; }
  }

  function open(id, action, trigger) {
    const item = items.get(id);
    if (!item) return;
    drawerId = id;
    if (!drawer.open) {
      returnFocus = trigger || document.activeElement;
      drawer.showModal();
      drawer.scrollTop = 0;
    }
    get('salesPipelineDrawerStatus').textContent = '';
    drawDrawer(item);
    if (action==='edit') edit(item.record);
    else if (action==='history') get('salesPipelineHistory').focus();
    else if (action==='follow') get('salesPipelineFollowUp').focus();
    else if (action==='stage') get('salesPipelineDrawerStage')?.focus();
    else if (action==='promote') drawer.querySelector('[data-drawer-action="promote"]')?.focus();
    else get('salesPipelineDrawerClose').focus();
  }

  async function drawerWrite(operation) {
    if (drawerBusy) return;
    const id = drawerId;
    const status = get('salesPipelineDrawerStatus');
    const body = get('salesPipelineDrawerBody');
    drawerBusy = true;
    body.inert = true;
    status.textContent = 'Saving…';
    try {
      const nextId = await operation();
      if (!drawer.open || drawerId!==id) return;
      if (typeof nextId==='string') drawerId = nextId;
      const item = items.get(drawerId);
      if (item) {
        drawDrawer(item);
        get('salesPipelineDrawerClose').focus();
        status.textContent = 'Saved.';
      }
    } catch (error) {
      status.textContent = error.message;
      const selector = get('salesPipelineDrawerStage');
      if (selector && items.has(drawerId)) selector.value = items.get(drawerId).stage;
    } finally {
      drawerBusy = false;
      body.inert = false;
    }
  }

  function updateTask(form, patch) {
    return drawerWrite(async()=>{
      await request('/v1/sales/follow-up-tasks/'+encodeURIComponent(form.dataset.pipelineTask),'PATCH',patch,{'Idempotency-Key':'pipeline-task-'+crypto.randomUUID()});
      await reload();
    });
  }

  for (const [key, control] of Object.entries(controls)) {
    control.addEventListener(key==='query'?'input':'change',()=>{
      if (key==='size') { size = Number(control.value); remember(); }
      if (key==='sort') columnSort.clear();
      pages.clear();
      render();
    });
  }
  get('salesPipelineSummary').addEventListener('click',event=>{
    const trigger = event.target.closest('[data-pipeline-jump]');
    if (!trigger) return;
    const section = root.querySelector('[data-pipeline-stage="'+trigger.dataset.pipelineJump+'"]');
    opened.set(stages[Number(trigger.dataset.pipelineJump)],true);
    remember();
    section.open = true;
    section.querySelector('summary').focus({preventScroll:true});
    section.scrollIntoView({block:'start'});
  });
  root.addEventListener('toggle',event=>{
    const key = event.target.dataset.pipelineStage;
    if (key === undefined || !root.contains(event.target)) return;
    const label = stages[Number(key)];
    if (event.target.open===(opened.get(label) ?? (label==='Contacted' && contactedAvailable))) return;
    opened.set(label,event.target.open);
    remember();
  },true);
  root.addEventListener('click',event=>{
    const button = event.target.closest('button');
    const section = event.target.closest('[data-pipeline-stage]');
    const stageIndex = section?.dataset.pipelineStage;
    const label = stages[Number(stageIndex)];
    if (button?.dataset.pipelineMore) { openMenu(button); return; }
    if (button?.dataset.pipelineFilter!==undefined) {
      const filter = button.dataset.pipelineFilter;
      controls.status.value = filter;
      pages.clear();
      render(records,{stage:stageIndex,selector:'[data-pipeline-filter="'+filter+'"]'});
      return;
    }
    if (button?.dataset.pipelineSort) {
      const key = button.dataset.pipelineSort;
      const [prior,direction] = columnSort.get(label) || globalSorting();
      columnSort.set(label,[key,prior===key?-direction:key==='last'||key==='value'?-1:1]);
      pages.set(label,1);
      render(records,{stage:stageIndex,selector:'[data-pipeline-sort="'+key+'"]'});
      return;
    }
    if (button?.dataset.pipelinePage) {
      const delta = button.dataset.pipelinePage;
      pages.set(label,(pages.get(label)||1)+Number(delta));
      render(records,{stage:stageIndex,selector:'[data-pipeline-page="'+delta+'"]'});
      return;
    }
    const row = event.target.closest('[data-pipeline-row]');
    if (row) open(row.dataset.pipelineRow,'view',row.querySelector('[data-pipeline-open]'));
  });
  menu.addEventListener('click',event=>{
    const action = event.target.closest('[data-pipeline-action]')?.dataset.pipelineAction;
    if (!action) return;
    const trigger = [...root.querySelectorAll('[data-pipeline-more]')].find(button=>button.dataset.pipelineMore===menuId);
    menu.hidePopover();
    open(menuId,action,trigger);
  });
  menu.addEventListener('toggle',event=>{
    if (event.newState==='closed') for (const button of root.querySelectorAll('[data-pipeline-more][aria-expanded="true"]')) button.setAttribute('aria-expanded','false');
  });
  get('salesPipelineDrawerClose').addEventListener('click',()=>drawer.close());
  drawer.addEventListener('click',event=>{
    if (event.target===drawer) { drawer.close(); return; }
    const action = event.target.closest('[data-drawer-action]')?.dataset.drawerAction;
    if (action==='edit') edit(items.get(drawerId).record);
    if (action==='promote') drawerWrite(()=>promote(drawerId));
    if (action==='complete') updateTask(event.target.closest('form'),{status:'completed'});
  });
  drawer.addEventListener('close',()=>{
    const fallback = [...root.querySelectorAll('[data-pipeline-open]')].find(button=>button.dataset.pipelineOpen===drawerId);
    (returnFocus?.isConnected ? returnFocus : fallback || root.querySelector('summary'))?.focus({preventScroll:true});
    drawerId = '';
  });
  drawer.addEventListener('change',event=>{
    if (event.target.id==='salesPipelineDrawerStage') drawerWrite(()=>move(drawerId,event.target.value));
  });
  drawer.addEventListener('submit',event=>{
    const form = event.target;
    event.preventDefault();
    if (form.id==='salesPipelineManualFollow') drawerWrite(async()=>{
      await request('/v1/sales/records/'+encodeURIComponent(drawerId),'PATCH',{next_follow_up:form.querySelector('input').value});
      await reload();
    });
    if (form.dataset.pipelineTask) updateTask(form,{due_at:form.querySelector('input').value});
    if (form.id==='salesPipelineAddTask') drawerWrite(async()=>{
      const record=items.get(drawerId)?.record;
      if (!record?.pipeline_company_id) throw new Error('Link this record to a company first.');
      await request('/v1/sales/follow-up-tasks','POST',{
        company_id:record.pipeline_company_id,record_id:record.id,
        title:form.elements.title.value.trim(),due_at:form.elements.due_at.value,
        notes:form.elements.notes.value.trim(),task_type:'follow_up',
      },{'Idempotency-Key':'pipeline-manual-task-'+crypto.randomUUID()});
      await reload();
    });
    if (form.id==='salesPipelineManualCommunication') drawerWrite(async()=>{
      await request('/v1/sales/activities','POST',{
        record_id:drawerId,activity_type:'manual_'+form.elements.channel.value+'_'+form.elements.direction.value,
        occurred_at:form.elements.date.value,summary:form.elements.summary.value.trim(),
      });
      await reload();
    });
  });
  return { render };
}
