'use strict';

(() => {
  const dialog = byId('grant-dialog'), body = byId('grant-body'), error = byId('grant-error');
  const timelineDialog = byId('grant-timeline-dialog'), timelineList = byId('grant-timeline-list');
  const timelineError = byId('grant-timeline-error'), timelineOlder = byId('grant-timeline-older');
  let timeline;
  const confirmDialog = byId('grant-confirm-dialog'), submit = byId('grant-confirm-submit');
  const confirmError = byId('grant-confirm-error'), statusText = byId('grant-status');
  const options = {headers:{'Content-Type':'application/json'}};
  const route = '/api/ssh-grants';
  let context, action, generation = 0, timer;
  const h = value => escape(String(value ?? ''));
  const tr = (key, params) => h(t(key, params));
  const button = (label, data, value = '') => `<button class="control" type="button" data-${data}="${h(value)}">${tr(label)}</button>`;
  const canManage = () => state.snapshot.ssh_grants?.can_manage === true;
  const warnings = new Set(['target_ineligible','target_endpoint_unavailable','target_ambiguous','target_duplicate',
    'prior_target_requires_review','grant_in_flight','grant_uncertain','key_owned',
    'key_duplicate','invalid_public_key','invalid_target','ledger_stale','writer_stop_required',
    'remote_verification_unavailable','target_verification_required','untrusted_management']);
  const showError = (node, err) => {
    node.hidden = false;
    node.textContent = t(warnings.has(err.message) ? 'grant_error_'+err.message : 'grant_error');
  };
  const endpoint = data => `${data.account}@${data.host.includes(':') ? '['+data.host+']' : data.host}:${data.port}`;
  async function request(path, method = 'GET', input) {
    const response = await fetch(route+path, {...options,method, body:input === undefined ? undefined : JSON.stringify(input),
      signal:AbortSignal.timeout(20000)});
    const data = await response.json();
    if (!response.ok) throw new Error(data?.detail?.code ?? 'failed');
    return data;
  }
  function collectionPath(found) {
    const params = new URLSearchParams();
    if (found.person) params.set('person',found.person.id);
    if (found.machine) params.set('source',found.machine.id);
    if (found.before) params.set('before',found.before);
    if (found.query) params.set('q',found.query);
    return '/history?'+params;
  }
  function open(found) {
    context = found;
    body.replaceChildren();
    statusText.textContent = '';
    byId('grant-title').textContent = t(found.keysOnly ? (canManage() ? 'grant_edit_keys' : 'grant_keys') : found.person ? 'grant_person' : found.machine ? 'grant_machine' : 'grant_history');
    if (!dialog.open) dialog.showModal();
    byId('grant-title').focus();
    void load();
  }
  function confirm(title, markup, label, run) {
    byId('grant-confirm-title').textContent = t(title);
    byId('grant-confirm-body').innerHTML = markup;
    confirmError.hidden = true;
    submit.textContent = t(label);
    action = run;
    confirmDialog.showModal();
    byId('grant-confirm-title').focus();
  }
  function keyForm(data) {
    const keys = data.keys.map(key => `<li class="grant-wrap"><code>${h(key.fingerprint)}</code>
      <p>${h(key.note)} · ${tr(key.disabled_at === null ? 'grant_key_on' : 'grant_key_off')}</p>
      ${data.can_manage ? button(key.disabled_at === null ? 'grant_disable' : 'grant_enable','grant-switch',key.id) : ''}
      </li>`).join('');
    return `<section class="configuration-section"><h3>${tr('grant_keys')}</h3>
      ${keys ? '<ul>'+keys+'</ul>' : '<p>'+tr('grant_no_keys')+'</p>'}
      ${data.can_manage ? `<form id="grant-key-form">
        <label><span>${tr('grant_public_key')}</span><textarea name="key" rows="2" maxlength="4096" required></textarea></label>
        <label><span>${tr('grant_device_note')}</span><input name="note" maxlength="160"></label>
        <button class="control" type="submit">${tr('grant_add_key')}</button>
      </form>` : ''}</section>`;
  }
  function targetForm(data, machine, source) {
    const target = data.target ?? {};
    const sources = machine.sources?.length ? machine.sources : [machine];
    return `<section class="configuration-section"><h3>${tr('grant_target')}</h3>
      ${sources.length>1 ? `<label><span>${tr('grant_source')}</span><select id="grant-source">
        ${sources.map(item=>`<option value="${h(item.id)}" ${source===item.id?'selected':''}>${h(item.name || item.label || item.id)}</option>`).join('')}</select></label>` : ''}
      <p>${tr(!data.eligible ? 'grant_error_target_ineligible'
        : data.can_verify_on_assignment ? 'grant_target_managed' : 'grant_target_help')}</p>
      ${data.can_manage && data.eligible && !data.can_verify_on_assignment ? `<form id="grant-target-form">
        <label><span>${tr('grant_host')}</span><input name="host" value="${h(target.host)}" maxlength="128" required></label>
        <label><span>${tr('grant_port')}</span><input name="port" type="number" value="${h(target.port ?? 22)}" min="1" max="65535" required></label>
        <label><span>${tr('grant_account')}</span><input name="account" value="${h(target.account)}" maxlength="32" required></label>
        <label><span>${tr('grant_host_key')}</span><textarea name="host_key" maxlength="4096" rows="2" required>${h(target.host_key)}</textarea></label>
        <button class="control" type="submit">${tr('grant_save_target')}</button>
      </form>` : ''}
      ${data.connection ? connection(data.connection) : ''}
      ${data.can_manage && target.verified ? button('grant_forget_target','grant-forget-target') : ''}</section>`;
  }
  function connection(data) {
    return `<details class="configuration-section"><summary>${tr('grant_connection')}</summary><p>${tr('grant_connection_help',{alias:data.alias})}</p>
      <p class="grant-wrap"><code>${h(data.host_fingerprint)}</code></p>
      ${[['command','grant_copy_command'],['config','grant_copy_config'],['known_hosts','grant_copy_pin']].map(([key,label]) =>
        `<pre class="grant-wrap" tabindex="0">${h(data[key])}</pre>${button(label,'grant-copy',key)}`).join('')}</details>`;
  }
  function historyRows(data) {
    return `<section class="configuration-section" id="grant-records-section"><h3>${tr('grant_history')}</h3><p>${tr('grant_not_live')}</p>
      ${data.slots.length ? `<ul class="grant-records">${data.slots.map(slot => `<li class="grant-wrap">
        <strong>${h(slot.machine_name)} · ${h(slot.person_name)}</strong>
        <p>${h(endpoint(slot))}<br><code>${h(slot.host_fp)}</code><br><code>${h(slot.fingerprint)}</code></p>
        <p>${tr('grant_state_'+slot.status)}
        ${slot.attempt_state && slot.attempt_state !== slot.status ? ' · '+tr('grant_state_'+slot.attempt_state) : ''}
        ${slot.external && slot.status !== 'external' ? ' · '+tr('grant_state_external') : ''}
        ${slot.uncertain && slot.status !== 'possible' ? ' · '+tr('grant_state_possible') : ''}</p>
        <details><summary>${tr('grant_attempts')}</summary><code>${h(slot.marker)}</code>
        <ul>${slot.attempts.map(job => `<li>${h(i18n.date(job.queued_at,{dateStyle:'short',timeStyle:'short'}))}
          · ${tr('grant_state_'+job.state)} · <code>${h(job.request_id)}</code></li>`).join('')}</ul></details>
        ${slot.checked_at ? `<p>${tr('grant_checked')} · ${h(i18n.date(slot.checked_at,{dateStyle:'short',timeStyle:'short'}))}
          ${slot.note ? '<br>'+h(slot.note) : ''}</p>` : ''}
        ${slot.evidence ? `<p>${tr(JSON.parse(slot.evidence).platform || JSON.parse(slot.evidence).external ?
           'grant_observed_present':'grant_observed_absent')}</p>` : ''}
        <div class="people-actions">${canManage() ? button('grant_inspect','grant-inspect',slot.id) : ''}
          ${canManage() && ['external','written','possible'].includes(slot.status) ? button('grant_removed','grant-removed',slot.id) : ''}</div>
        </li>`).join('')}</ul>` : `<p>${tr('grant_no_history')}</p>`}
      <div class="people-actions">${button('grant_refresh','grant-refresh')}
      ${data.next_before ? button('grant_older','grant-older',data.next_before) : ''}</div></section>`;
  }
  function usagePath(found) {
    return '/usage?'+(found.person ? 'person='+found.person.id : 'source='+encodeURIComponent(found.machine.id));
  }
  function timeTag(at) {
    return at === null ? '—' :
      `<time class="mono" datetime="${h(new Date(at).toISOString())}">${h(i18n.date(at,{dateStyle:'short',timeStyle:'medium'}))}</time>`;
  }

  function usedList(found, usage) {
    return `<section class="configuration-section" id="grant-used-section">
      <h3>${tr(found.person ? 'grant_used_machines' : 'grant_used_people')}</h3>
      <p>${tr('grant_usage_help')}</p>
      ${usage.pairs.length ? '<ul>'+usage.pairs.map(pair => {
        const other = found.person ? pair.machine_name : pair.person_name;
        return `<li>
          <strong class="grant-wrap grant-usage-name">${h(other)}</strong>
          <p>${tr('grant_last_delivery')} · ${timeTag(pair.last_delivered_at)}<br>
            ${tr('grant_last_release')} · ${timeTag(pair.last_released_at)}</p>
          <button type="button" class="control" data-grant-timeline="${h(pair.machine_key)}"
            data-timeline-person="${h(pair.person_id)}" data-timeline-label="${h(pair.machine_name+' · '+pair.person_name)}"
            aria-label="${tr('grant_timeline_for',{name:other})}">${tr('grant_timeline_view')}</button>
        </li>`;
      }).join('')+'</ul>' : '<p>'+tr('grant_no_history')+'</p>'}</section>`;
  }

  async function loadTimeline() {
    const found = timeline;
    const params = new URLSearchParams({machine:found.machine,person:found.person});
    if (found.before) params.set('before',found.before);
    timelineOlder.disabled = true;
    timelineError.hidden = true;
    timelineList.setAttribute('aria-busy','true');
    try {
      const data = await request('/usage/timeline?'+params);
      if (timeline !== found || !timelineDialog.open) return;
      byId('grant-timeline-range').innerHTML = tr('grant_timeline_range') + ' · '
        + timeTag(data.oldest_at) + ' – ' + timeTag(data.latest_at);
      timelineList.insertAdjacentHTML('beforeend',data.events.map(event =>
        `<li data-event-type="${h(event.type)}">${tr('grant_timeline_event_'+event.type)} · ${timeTag(event.at)}</li>`).join(''));
      found.before = data.next_before;
      if (!found.before && document.activeElement === timelineOlder) timelineList.focus();
      timelineOlder.hidden = !found.before;
    } catch (err) {
      if (timeline === found && timelineDialog.open) showError(timelineError,err);
    } finally {
      if (timeline === found) {
        timelineOlder.disabled = false;
        timelineList.removeAttribute('aria-busy');
      }
    }
  }

  function openTimeline(selected) {
    timeline = {machine:selected.dataset.grantTimeline,person:selected.dataset.timelinePerson};
    timelineList.replaceChildren();
    byId('grant-timeline-range').textContent = '';
    byId('grant-timeline-pair').textContent = selected.dataset.timelineLabel;
    timelineOlder.hidden = true;
    timelineDialog.showModal();
    byId('grant-timeline-title').focus();
    void loadTimeline();
  }

  timelineOlder.addEventListener('click', () => void loadTimeline());
  byId('grant-timeline-close').addEventListener('click', () => timelineDialog.close());
  timelineDialog.addEventListener('close', () => {
    if (!timelineDialog.open) timeline = null;
  });

  async function load() {
    const found = context;
    const version = ++generation;
    clearTimeout(timer);
    error.hidden = true;
    try {
      const [data, detail, usage] = await Promise.all([found.keysOnly ? null : request(collectionPath(found)),
        found.person ? request('/keys/'+found.person.id) : found.machine
          ? request('/targets/'+encodeURIComponent(found.source ?? found.machine.id)) : null,
        !found.keysOnly && (found.person || found.machine) ? request(usagePath(found)) : null]);
      if (!dialog.open || version!==generation) return;
      found.data = data;
      found.detail = detail;
      const name = found.person?.name ?? found.machine?.name;
      body.innerHTML = (name ? `<p class="grant-wrap">${h(name)}</p>` :
        `<form id="grant-history-search"><label><span>${tr('grant_search')}</span>
          <input type="search" name="query" value="${h(found.query)}" maxlength="160"></label>
          <button class="control" type="submit">${tr('grant_search_action')}</button></form>`)
        + (usage ? usedList(found, usage) : '')
        + (found.person ? keyForm(detail) : detail ? targetForm(detail,found.machine,found.source ?? found.machine.id) : '')
        + (data ? historyRows(data) : '');
      scheduleHistory(found,version);
    } catch (err) { if (dialog.open && version===generation) showError(error,err); }
  }
  function scheduleHistory(found, version) {
    if (!found.data?.slots.some(slot => ['queued','sending'].includes(slot.attempt_state))) return;
    timer = setTimeout(async () => {
      if (!dialog.open || version!==generation) return;
      const section = byId('grant-records-section');
      if (confirmDialog.open || timelineDialog.open || section.contains(document.activeElement)
          || byId('grant-used-section')?.contains(document.activeElement)) {
        scheduleHistory(found,version);
        return;
      }
      try {
        const [data, usage] = await Promise.all([request(collectionPath(found)),
          found.person || found.machine ? request(usagePath(found)) : null]);
        if (!dialog.open || version!==generation) return;
        if (!section.contains(document.activeElement) && !confirmDialog.open && !timelineDialog.open
            && !byId('grant-used-section')?.contains(document.activeElement)) {
          section.outerHTML = historyRows(data);
          if (usage) byId('grant-used-section').outerHTML = usedList(found, usage);
          found.data = data;
        }
      } catch { /* Keep the current rows and let the refresh control report an error. */ }
      scheduleHistory(found,version);
    },1800);
  }
  confirmDialog.addEventListener('cancel', event => { if (submit.disabled) event.preventDefault(); });
  byId('grant-confirm-cancel').addEventListener('click', () => confirmDialog.close());
  submit.addEventListener('click', async () => {
    submit.disabled = byId('grant-confirm-cancel').disabled = true;
    confirmError.hidden = true;
    try {
      await action();
      confirmDialog.close();
    } catch (err) { showError(confirmError,err); }
    finally { submit.disabled = byId('grant-confirm-cancel').disabled = false; }
  });
  byId('grant-close').addEventListener('click', () => dialog.close());
  dialog.addEventListener('close', () => { clearTimeout(timer); generation++; body.replaceChildren(); });
  document.addEventListener('click', event => {
    const selected = event.target.closest('button');
    if (!selected) return;
    if (selected.hasAttribute('data-grant-person') || selected.hasAttribute('data-grant-keys')) {
      const person = directoryPeople().find(item=>item.id===Number(selected.dataset.grantPerson ?? selected.dataset.grantKeys));
      if (person) open({person, keysOnly:selected.hasAttribute('data-grant-keys')});
    } else if (selected.hasAttribute('data-grant-machine')) {
      const machine = state.snapshot.machines.find(item=>item.id===selected.dataset.grantMachine);
      if (machine) open({machine});
    } else if (selected.hasAttribute('data-grant-history')) open({});
  });
  body.addEventListener('change', event => {
    if (event.target.id === 'grant-source') { context.source = event.target.value; void load(); }
  });
  body.addEventListener('submit', async event => {
    event.preventDefault();
    const form = event.target, data = new FormData(form), selected = event.submitter;
    if (selected) selected.disabled = true;
    try {
      if (form.id === 'grant-history-search') {
        context.query = data.get('query');
        context.before = undefined;
      } else if (form.id === 'grant-key-form') {
        await request('/keys/'+context.person.id,'POST',{public_key:data.get('key'),note:data.get('note')});
      } else if (form.id === 'grant-target-form') {
        await request('/targets/'+encodeURIComponent(context.source ?? context.machine.id),'PUT',{
          host:data.get('host'),port:Number(data.get('port')),account:data.get('account'),host_key:data.get('host_key')});
      }
      await load();
    } catch (err) { showError(error,err); }
    finally { if (selected) selected.disabled = false; }
  });
  body.addEventListener('click', async event => {
    const selected = event.target.closest('button');
    if (!selected) return;
    const data = selected.dataset;
    if ('grantTimeline' in data) {
      openTimeline(selected);
      return;
    }
    if ('grantRefresh' in data || 'grantOlder' in data) {
      context.before = Number(data.grantOlder) || undefined;
      await load();
      return;
    }
    selected.disabled = true;
    try {
      if ('grantForgetTarget' in data) {
        confirm('grant_forget_target', `<p>${tr('grant_forget_target_help')}</p>`, 'grant_forget_target', async () => {
          await request('/targets/'+encodeURIComponent(context.source ?? context.machine.id),'DELETE');
          await load();
        });
        return;
      }
      if ('grantCopy' in data) {
        const value = context.detail.connection[data.grantCopy];
        if (navigator.clipboard && window.isSecureContext) {
          try { await navigator.clipboard.writeText(value); statusText.textContent = t('grant_copied'); return; }
          catch { /* On denied clipboard access, select the exact text for manual copy. */ }
        }
        const range = document.createRange();
        range.selectNodeContents(selected.previousElementSibling);
        window.getSelection().removeAllRanges();
        window.getSelection().addRange(range);
        statusText.textContent = t('grant_selected');
        return;
      }
      if ('grantSwitch' in data) {
        const key = context.detail.keys.find(item=>item.id===Number(data.grantSwitch));
        await request('/keys/'+context.person.id+'/'+key.id,'PUT',{enabled:key.disabled_at!==null});
        await load();
        return;
      }
      const slot = context.data.slots.find(item=>item.id===Number(data.grantRemoved ?? data.grantInspect));
      if (!slot) return;
      if ('grantInspect' in data) {
        await request('/history/'+slot.id+'/inspect','POST',{version:slot.version});
        await load();
      } else {
        confirm('grant_removed', `<p class="grant-wrap">${h(endpoint(slot))}<br><code>${h(slot.host_fp)}</code><br>
          <code>${h(slot.fingerprint)}</code></p><p>${tr('grant_manual_help')}</p>
          ${slot.uncertain ? `<label class="check-label"><input id="grant-writer-stopped" type="checkbox">
            <span>${tr('grant_writer_stopped')}</span></label>` : ''}
          <label><span>${tr('grant_device_note')}</span><textarea id="grant-note" maxlength="500"></textarea></label>`,
          'grant_removed',async () => {
            await request('/history/'+slot.id+'/removed','POST',{version:slot.version,removed:true,
              writer_stopped:Boolean(byId('grant-writer-stopped')?.checked),note:byId('grant-note').value});
            await load();
            void refresh();
          });
      }
    } catch (err) { showError(error,err); }
    finally { selected.disabled = false; }
  });
  const saveReports = new Map();
  function saveStatus(channel,machine) {
    const report = saveReports.get(channel);
    return report && report.machine === machine ? report.text : '';
  }
  function paintSaveStatus(node) {
    if (!node) return;
    node.textContent = saveStatus(node.dataset.grantSaveStatus,node.dataset.grantMachineId);
    node.hidden = !node.textContent;
  }
  function reportSave(channel, grants, machine) {
    const token = {machine,text:''};
    saveReports.set(channel,token);
    const reports = grants.filter(Boolean);
    const states = new Map();
    for (const result of reports) {
      if (result.jobs.length) states.set(result.request_id,{queued:result.jobs.length});
    }
    function paint() {
      if (saveReports.get(channel)!==token) return;
      const codes = [...new Set(reports.flatMap(result => result.problems))];
      const counts = {};
      for (const current of states.values()) for (const [key,count] of Object.entries(current))
        counts[key] = (counts[key] ?? 0) + count;
      const pending = (counts.queued ?? 0) + (counts.sending ?? 0);
      const skipped = reports.reduce((sum,result) => sum + result.already_handled,0);
      const parts = reports.length ? [t('grant_assignment_saved'),
        ...(pending ? [t('grant_pending_count',{count:pending})] : []),
        ...['written','external','failed','possible','cancelled'].filter(key => counts[key]).map(key =>
          t('grant_status_count',{state:t('grant_state_'+key),count:counts[key]})),
        ...(skipped ? [t('grant_skipped_count',{count:skipped})] : []),
        ...codes.map(code => t(warnings.has(code) ? 'grant_error_'+code : 'grant_error'))] : [];
      token.text = parts.join(' · ');
      document.querySelectorAll(`[data-grant-save-status="${channel}"]`).forEach(paintSaveStatus);
    }
    async function poll(round) {
      if (saveReports.get(channel)!==token) return;
      const pending = [...states].filter(([,s]) => s.queued || s.sending);
      if (!pending.length || round===90) return;
      await Promise.allSettled(pending.map(async ([id]) => {
        const result = await request('/requests/'+id);
        if (Object.keys(result.states).length) states.set(id,result.states);
      }));
      paint();
      if ([...states.values()].some(s=>s.queued || s.sending)) setTimeout(()=>void poll(round+1),1000);
    }
    paint();
    if (states.size) setTimeout(()=>void poll(0),500);
  }

  window.WattlineGrants = {
    reportSave, paintSaveStatus,
    async removePerson(id) {
      try {
        // Fetch current history, including pagination, so the warning doesn't rely on a stale snapshot.
        const machines = new Set();
        let before;
        do {
          const result = await request('/history?person='+id+(before ? '&before='+before : ''));
          for (const slot of result.slots) {
            if (['written','external','possible'].includes(slot.status) || ['queued','sending'].includes(slot.attempt_state))
              machines.add(slot.generation);
          }
          before = result.next_before;
        } while (before);
        if (!machines.size) return changePeople(id,{remove:true});
        confirm('remove_person',`<p>${tr('grant_delete_warning',{count:machines.size})}</p>`,'remove_person',
          () => changePeople(id,{remove:true}));
      } catch (err) { showError(peopleError,err); }
    }
  };
})();
