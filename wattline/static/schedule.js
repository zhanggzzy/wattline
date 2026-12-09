'use strict';

const scheduleState = {query:{}, list:false, request:null, data:null};

function openUsageSchedule(remember = true) {
  state.page = 'schedule';
  state.machine = state.gpu = state.group = null;
  state.trail = [];
  state.focused = false;
  if (remember) updateWorkspaceURL('schedule');
  renderPage(true);
  byId('page-heading')?.focus();
  window.scrollTo(0,0);
}

function schedulePage() {
  const q = scheduleState.query;
  const clusterOptions = `<option value="">${t('all')}</option>` +
    groupList('cluster').map(row => `<option value="${escape(row.id)}" ${row.id === q.cluster ? 'selected' : ''}>${escape(row.name)}</option>`).join('');
  return `<section class="page-title"><div><p class="eyebrow">WATTLINE / ${t('usage_schedule')}</p>${heading(t('usage_schedule'))}</div></section>
    <section class="panel schedule-panel" id="schedule-panel">
      <form id="schedule-form" class="schedule-controls">
        <label>${t('schedule_period')} <select id="schedule-period" name="period">
          <option value="week" ${q.period === 'week' ? 'selected' : ''}>${t('schedule_week')}</option>
          <option value="day" ${q.period === 'day' ? 'selected' : ''}>${t('schedule_day')}</option>
          <option value="custom" ${q.period === 'custom' ? 'selected' : ''}>${t('schedule_custom')}</option></select></label>
        <div id="schedule-week-controls" ${q.period && q.period !== 'week' ? 'hidden' : ''}>
          <button id="schedule-week-back" type="button" class="control" aria-label="${t('schedule_previous_week')}">←</button>
          <button id="schedule-week-next" type="button" class="control" aria-label="${t('schedule_next_week')}">→</button>
        </div>
        <div id="schedule-dates" ${q.period === 'custom' ? '' : 'hidden'}>
          <label>${t('schedule_from')} <input type="date" name="first" value="${escape(q.first || '')}"></label>
          <label>${t('schedule_to')} <input type="date" name="last" value="${escape(q.last || '')}"></label>
        </div>
        <label>${t('rooms')} <select id="schedule-room" name="room">${roomOptions(q.room,true).replace(/<option value="unassigned"[^>]*>[^<]*<\/option>/,'')}</select></label>
        <label>${t('clusters')} <select id="schedule-cluster" name="cluster">${clusterOptions}</select></label>
        <label>${t('assignees')} <select id="schedule-person" name="person_id"><option value="">${t('all')}</option>${directoryPeople().map(person =>
          `<option value="${person.id}" ${String(person.id) === q.person_id ? 'selected' : ''}>${escape(person.name)}</option>`).join('')}</select></label>
        <label>${t('machines')} <input type="search" maxlength="120" name="q" value="${escape(q.q || '')}"></label>
        <label class="check-label"><input name="only_anomaly" type="checkbox" ${q.only_anomaly ? 'checked' : ''}>${t('schedule_anomalies_only')}</label>
        <label class="check-label"><input name="include_storage" type="checkbox" ${q.include_storage ? 'checked' : ''}>${t('schedule_include_storage')}</label>
        <button id="schedule-apply" class="control primary-control" type="submit">${t('schedule_apply')}</button>
        <button id="schedule-view" class="control" type="button" aria-pressed="${scheduleState.list}">${t('schedule_list')}</button>
      </form>
      <div class="schedule-body">
        <p id="schedule-state" role="status"></p>
        <div id="schedule-result"></div>
        <p class="schedule-disclaimer">${t('schedule_disclaimer')}</p>
      </div>
    </section>`;
}

function mountSchedule() {
  const form = byId('schedule-form');
  if (!form) return;
  function remember() {
    const previous = scheduleState.query;
    scheduleState.query = Object.fromEntries(new FormData(form));
    scheduleState.query.week = scheduleState.query.period === 'week' ? (previous.week || 0) : 0;
  }
  form.addEventListener('submit',event => {
    event.preventDefault();
    remember();
    void loadSchedule();
  });
  byId('schedule-period').addEventListener('change', () => {
    remember();
    const active = scheduleState.query.period;
    byId('schedule-dates').hidden = active !== 'custom';
    byId('schedule-week-controls').hidden = active !== 'week';
    if (active !== 'custom') void loadSchedule();
  });
  for (const [id,delta] of [['schedule-week-back',-1],['schedule-week-next',1]]) {
    byId(id).addEventListener('click', () => {
      remember();
      scheduleState.query.week = Math.max(-520,Math.min(520,(scheduleState.query.week || 0)+delta));
      void loadSchedule();
    });
  }
  byId('schedule-view').addEventListener('click', event => {
    scheduleState.list = !scheduleState.list;
    event.currentTarget.setAttribute('aria-pressed',String(scheduleState.list));
    if (scheduleState.data) paintSchedule(scheduleState.data);
  });
  if (scheduleState.data) paintSchedule(scheduleState.data);
  if (scheduleState.query.period !== 'custom' || scheduleState.query.first && scheduleState.query.last) {
    void loadSchedule();
  }
}

async function loadSchedule() {
  scheduleState.request?.abort();
  const request = new AbortController();
  scheduleState.request = request;
  const q = scheduleState.query;
  const form = byId('schedule-form');
  const result = byId('schedule-result');
  if (!form || !result) return;
  const parameters = new URLSearchParams();
  for (const name of ['room','cluster','person_id','q']) if (q[name]) parameters.set(name,q[name]);
  for (const name of ['only_anomaly','include_storage']) if (q[name]) parameters.set(name,'true');
  if (q.period === 'custom') {
    if (!q.first || !q.last) {
      scheduleState.data = null;
      result.replaceChildren();
      byId('schedule-state').textContent = t('schedule_invalid_range');
      return;
    }
    parameters.set('first',q.first);
    parameters.set('last',q.last);
  } else {
    parameters.set('period',q.period || 'week');
    if (q.period !== 'day' && q.week) parameters.set('week',q.week);
  }
  byId('schedule-state').textContent = t('schedule_loading');
  try {
    const response = await fetch('/api/schedule/machines?'+parameters,{signal:request.signal});
    if (!response.ok) throw new Error(response.status === 422 ? 'schedule_invalid_range' : 'schedule_unavailable');
    const data = await response.json();
    if (request.signal.aborted || !form.isConnected) return;
    scheduleState.data = data;
    paintSchedule(data);
  } catch (error) {
    if (request.signal.aborted || !form.isConnected) return;
    scheduleState.data = null;
    result.replaceChildren();
    byId('schedule-state').textContent = t(error.message === 'schedule_invalid_range' ? 'schedule_invalid_range' : 'schedule_unavailable');
  }
}

function paintSchedule(data) {
  const status = byId('schedule-state');
  const result = byId('schedule-result');
  if (!status || !result) return;
  const zone = data.archive_timezone;
  const fmt = (at,withTime=true) => Number.isFinite(at) ? i18n.date(at,{timeZone:zone,month:'short',day:'numeric',
    ...(withTime ? {hour:'2-digit',minute:'2-digit'} : {})}) : '—';
  const range = item => escape(fmt(item.from)+' – '+fmt(item.to));
  const title = span => span.entry_kind === 'shared' ? t('shared_user') : span.person_id === null
    ? t('schedule_removed_person',{name:span.person_name_snapshot}) : span.person_name_snapshot;
  const baseline = span => span.start_known ? '' : ' · '+t('schedule_unknown_start',{time:fmt(span.observed_baseline_at)});
  const headingLink = machine => `<button class="control schedule-device" type="button" data-host="${escape(machine.id)}">${escape(machine.name)}</button>`;
  const observation = machine => statusBadgeForSchedule(machine) + ` <span>${escape(fmt(machine.observed_at))}</span>`
    + (machine.active_alert_id ? ` <button type="button" class="control" data-event="${machine.active_alert_id}">${t('schedule_active_alert')}</button>` : '');
  const issue = mark => mark.severity === 'critical' ? t('schedule_critical') : t('schedule_warning');
  const itemList = (items,text,classes='') => items.length ? `<ul class="${classes}">${items.map(item => `<li>${text(item)} <small>${range(item)}</small></li>`).join('')}</ul>` : '—';
  status.textContent = zone+' · '+fmt(data.from)+' – '+fmt(data.to)
    + (data.to <= data.tracking_enabled_at ? ' · '+t('schedule_untracked') : '');
  if (!data.machines.length) {
    result.innerHTML = `<p class="empty">${t('schedule_no_match')}</p>`;
    return;
  }
  const list = `<div class="schedule-semantic"><table><caption class="sr-only">${t('usage_schedule')}</caption>
    <thead><tr><th scope="col">${t('machines')}</th><th scope="col">${t('schedule_observation')}</th><th scope="col">${t('assignees')}</th><th scope="col">${t('schedule_anomaly')}</th></tr></thead>
    <tbody>${data.machines.map(machine => `<tr><th scope="row">${headingLink(machine)}</th>
      <td data-label="${t('schedule_observation')}">${observation(machine)}</td>
      <td data-label="${t('assignees')}">${itemList(machine.spans,item => escape(title(item)+baseline(item)),'schedule-spans')}</td>
      <td data-label="${t('schedule_anomaly')}">${itemList(machine.anomalies,issue)}</td></tr>`).join('')}</tbody></table></div>`;
  if (scheduleState.list) {
    result.className = 'schedule-list-mode';
    result.innerHTML = list;
    return;
  }
  result.className = '';
  const back = '<i class="schedule-untracked" aria-hidden="true"></i>';
  const position = (item,label,css) => `<span class="schedule-block ${css}" data-from="${item.from}" data-to="${item.to}" title="${escape(label)}">${escape(label)}</span>`;
  const grid = `<div class="schedule-grid">
    <div class="schedule-row schedule-grid-head"><span>${t('machines')}</span><span>${t('schedule_observation')}</span>
      <div class="schedule-axis">${data.boundaries.slice(0,-1).map((at,i) =>
        `<span data-ratio="${(data.boundaries[i+1]-at)/(data.to-data.from)}">${escape(fmt(at, data.to-data.from <= 90_000_000))}</span>`).join('')}</div></div>
    ${data.machines.map(machine => {
      const lanes = [];
      for (const span of machine.spans) {
        const lane = lanes.find(items => items.at(-1).to <= span.from);
        if (lane) lane.push(span);
        else lanes.push([span]);
      }
      return `<div class="schedule-row">
        <div>${headingLink(machine)}</div><div class="schedule-observation">${observation(machine)}</div>
        <div class="schedule-tracks">
          <div class="schedule-anomaly" aria-label="${t('schedule_anomaly')}">${machine.anomalies.map(mark =>
           position(mark,issue(mark)+' · '+fmt(mark.from)+' – '+fmt(mark.to),mark.severity === 'critical' ? 'critical' : 'warning')).join('')}</div>
          ${(lanes.length ? lanes : [[]]).map((items,i) => `<div class="schedule-lane ${i%3 === 1 ? 'second' : i%3 === 2 ? 'third' : ''}">${back}${items.map(span =>
            position(span,title(span)+baseline(span),`${span.start_known ? '' : 'unknown-start'} ${span.entry_kind === 'shared' ? 'legacy-shared' : ''}`)).join('')}</div>`).join('')}
        </div></div>`;
    }).join('')}</div>`;
  result.innerHTML = grid+list;
  const percent = at => Math.max(0,Math.min(100,100*(at-data.from)/(data.to-data.from)));
  for (const element of result.querySelectorAll('.schedule-block')) {
    const left = percent(Number(element.dataset.from));
    element.style.left = left+'%';
    element.style.width = (percent(Number(element.dataset.to))-left)+'%';
  }
  for (const element of result.querySelectorAll('.schedule-axis span')) {
    element.style.flexBasis = (Number(element.dataset.ratio)*100)+'%';
  }
  for (const element of result.querySelectorAll('.schedule-untracked')) {
    element.style.width = percent(data.tracking_enabled_at)+'%';
  }
}

function statusBadgeForSchedule(machine) {
  return status(machine.status,machineStates[machine.status] ?? machine.status);
}
