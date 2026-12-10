'use strict';

(() => {
  const dialog = byId('grant-dialog'), body = byId('grant-body'), error = byId('grant-error');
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
    'no_enabled_keys','preview_stale','prior_target_requires_review','grant_in_flight','key_owned',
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
    byId('grant-title').textContent = t(found.person ? 'grant_person' : found.machine ? 'grant_machine' : 'grant_history');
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
  async function preview(machine, actionType, ids, label) {
    const result = await request('/previews/'+encodeURIComponent(machine),'POST',{action:actionType,person_ids:ids});
    const people = new Map(directoryPeople().map(person => [person.id, person.name]));
    confirm('grant_preview', `<p class="grant-wrap">${h(endpoint(result.target))}<br>${h(result.target.host_fp)}</p>
      <p>${tr('grant_preview_help')}</p>${actionType === 'assign'
        ? `<p>${tr('assignees')} · ${h(result.person_ids.map(id => people.get(id) ?? id).join(', '))}</p>` : ''}
      <ul>${result.keys.map(key => `<li class="grant-wrap">${h(people.get(key.person) ?? key.person)}<br>
        <code>${h(key.fingerprint)}</code></li>`).join('')}</ul>`,label, async () => {
      await request('/confirm','POST',{preview_id:result.preview_id});
      snapshotRevision++;
      await refresh();
      if (assigneeDialog.open && actionType === 'assign') assigneeDialog.close();
      if (dialog.open) await load();
    });
  }
  byId('assignee-grant').addEventListener('click', async event => {
    event.target.disabled = assigneeSave.disabled = true;
    assigneeError.hidden = true;
    try {
      await preview(assigneeForm.dataset.machine,'assign',[...assigneeSelection],'grant_save');
    } catch (err) { showError(assigneeError,err); }
    finally { event.target.disabled = assigneeSave.disabled = false; }
  });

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
      <p>${tr(data.eligible ? 'grant_target_help' : 'grant_error_target_ineligible')}</p>
      ${data.can_manage && data.eligible ? `<form id="grant-target-form">
        <label><span>${tr('grant_host')}</span><input name="host" value="${h(target.host)}" maxlength="128" required></label>
        <label><span>${tr('grant_port')}</span><input name="port" type="number" value="${h(target.port ?? 22)}" min="1" max="65535" required></label>
        <label><span>${tr('grant_account')}</span><input name="account" value="${h(target.account)}" maxlength="32" required></label>
        <label><span>${tr('grant_host_key')}</span><textarea name="host_key" maxlength="4096" rows="2" required>${h(target.host_key)}</textarea></label>
        <label class="check-label"><input name="verified" type="checkbox" required><span>${tr('grant_verified')}</span></label>
        <button class="control" type="submit">${tr('save')}</button>
      </form>` : ''}
      ${data.connection ? connection(data.connection) : ''}
      ${data.can_manage && target.verified ? button('grant_forget_target','grant-forget-target') : ''}
      ${data.can_manage && data.writable && machine.assigned_users?.length ? `<form id="grant-resend">
        <fieldset class="assignee-options"><legend>${tr('grant_resend')}</legend>
        ${machine.assigned_users.map(person=>`<label class="check-label"><input type="checkbox" name="person" value="${h(person.id)}">
          <span>${h(person.name)}</span></label>`).join('')}</fieldset>
        <button class="control" type="submit">${tr('grant_preview')}</button>
      </form>` : ''}</section>`;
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
  async function load() {
    const found = context;
    const version = ++generation;
    clearTimeout(timer);
    error.hidden = true;
    try {
      const [data, detail] = await Promise.all([request(collectionPath(found)),
        found.person ? request('/keys/'+found.person.id) : found.machine
          ? request('/targets/'+encodeURIComponent(found.source ?? found.machine.id)) : null]);
      if (!dialog.open || version!==generation) return;
      found.data = data;
      found.detail = detail;
      const name = found.person?.name ?? found.machine?.name;
      body.innerHTML = (name ? `<p class="grant-wrap">${h(name)}</p>` :
        `<form id="grant-history-search"><label><span>${tr('grant_search')}</span>
          <input type="search" name="query" value="${h(found.query)}" maxlength="160"></label>
          <button class="control" type="submit">${tr('grant_search_action')}</button></form>`)
        + (found.person ? keyForm(detail) : detail ? targetForm(detail,found.machine,found.source ?? found.machine.id) : '')
        + historyRows(data);
      scheduleHistory(found,version);
    } catch (err) { if (dialog.open && version===generation) showError(error,err); }
  }
  function scheduleHistory(found, version) {
    if (!found.data?.slots.some(slot => ['queued','sending'].includes(slot.attempt_state))) return;
    timer = setTimeout(async () => {
      if (!dialog.open || version!==generation) return;
      const section = byId('grant-records-section');
      if (confirmDialog.open || section.contains(document.activeElement)) {
        scheduleHistory(found,version);
        return;
      }
      try {
        const data = await request(collectionPath(found));
        if (!dialog.open || version!==generation) return;
        if (!section.contains(document.activeElement) && !confirmDialog.open) {
          section.outerHTML = historyRows(data);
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
    if (selected.hasAttribute('data-grant-person')) {
      const person = directoryPeople().find(item=>item.id===Number(selected.dataset.grantPerson));
      if (person) open({person});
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
          host:data.get('host'),port:Number(data.get('port')),account:data.get('account'),host_key:data.get('host_key'),
          verified:data.has('verified')});
      } else if (form.id === 'grant-resend') {
        await preview(context.machine.id,'resend',data.getAll('person').map(Number),'grant_resend');
        return;
      }
      await load();
    } catch (err) { showError(error,err); }
    finally { if (selected) selected.disabled = false; }
  });
  body.addEventListener('click', async event => {
    const selected = event.target.closest('button');
    if (!selected) return;
    const data = selected.dataset;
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
  window.WattlineGrants = {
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
