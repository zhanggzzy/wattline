'use strict';

const allocation = {
  coords:{}, draft:{}, undo:[], redo:[], tasks:[], selected:null, pool:'people',
  locked:false, lines:true, dock:true, zoom:1, pan:{x:0,y:0}, drag:null,
  saving:false, message:'', bad:null, proposal:null, request:null, pendingPaint:false,
};
const allocationFields = ['room_id','cluster_ids','person_ids','shared','task_ids'];
const allocRoom = id => groupRecord('room',id)?.name ?? t('no_room');
const allocCluster = id => groupRecord('cluster',id)?.name ?? String(id);
const allocPerson = id => directoryPeople().find(item => item.id === id)?.name ?? String(id);
const allocTask = id => allocation.tasks.find(item => item.id === id);
const allocationClone = value => structuredClone(value);
const itemKey = (kind,id) => kind+':'+id;
const allocationRows = () => nodes().filter(node => node.resource_revision);
const allocationButton = (id,key,extra='') => `<button id="${id}" class="control" type="button" ${extra}>${t(key)}</button>`;

try {
  const stored = JSON.parse(localStorage.getItem('wattline.allocate.layout.v1') || '{}');
  if (stored && typeof stored === 'object') {
    for (const [key,value] of Object.entries(stored)) {
      if (/^(machine|room|cluster):[a-z0-9_.-]+$/i.test(key) && value &&
        ['x','y','w','h'].every(field => Number.isFinite(value[field]) && Math.abs(value[field]) <= 20000) &&
        value.w > 0 && value.h > 0) allocation.coords[key] = value;
    }
  }
} catch {}

function saveAllocationLayout() {
  try { localStorage.setItem('wattline.allocate.layout.v1',JSON.stringify(allocation.coords)); } catch {}
}

function openAllocation(remember = true) {
  state.page = 'allocate';
  state.machine = state.gpu = state.group = null;
  state.trail = [];
  state.focused = false;
  if (remember) updateWorkspaceURL('allocate');
  renderPage(true);
  byId('page-heading')?.focus();
  window.scrollTo(0,0);
}

function allocationBase(id) {
  const node = allocationRows().find(item => item.id === id);
  return node && {room_id:node.room_id ?? null, cluster_ids:[...(node.cluster_ids ?? [])].sort(),
    person_ids:(node.assigned_users ?? []).map(item => item.id).sort((a,b) => a-b),
    shared:node.assignment_mode === 'shared', task_ids:[...(node.task_ids ?? [])].sort(),
    resource_revision:node.resource_revision};
}

function allocationValue(id) {
  return allocation.draft[id]?.value ?? allocationBase(id);
}

function allocationEdits(base,value) {
  return Object.fromEntries(allocationFields.filter(field =>
    JSON.stringify(base[field]) !== JSON.stringify(value[field])).map(field => [field,value[field]]));
}

function changeAllocation(id, edit, paint=true) {
  if (allocation.saving) return;
  const base = allocation.draft[id]?.base ?? allocationBase(id);
  if (!base) return;
  const before = allocation.draft[id]?.value ?? base;
  const value = {...before,...edit};
  for (const key of ['cluster_ids','task_ids']) value[key] = [...new Set(value[key])].sort();
  value.person_ids = [...new Set(value.person_ids)].sort((a,b) => a-b);
  if (value.shared) value.person_ids = [];
  if (!Object.keys(allocationEdits(before,value)).length) {
    allocationMessage('allocation_unchanged');
    return;
  }
  allocation.undo = [...allocation.undo.slice(-49),allocationClone(allocation.draft)];
  allocation.redo = [];
  if (!Object.keys(allocationEdits(base,value)).length) delete allocation.draft[id];
  else allocation.draft[id] = {base,value};
  allocation.bad = null;
  allocation.message = '';
  if (paint) paintAllocation(true);
}

function undoAllocation(redo=false) {
  if (allocation.saving) return;
  const take = redo ? allocation.redo : allocation.undo;
  const put = redo ? allocation.undo : allocation.redo;
  if (!take.length) return;
  put.push(allocationClone(allocation.draft));
  allocation.draft = take.pop();
  paintAllocation(true);
}

function layoutAllocation(reset=false) {
  const rooms = groupList('room');
  const hosts = allocationRows();
  const roomWidth = 488;
  let cursor = {x:45,y:48,max:0};
  const initially = {};
  function roomArea(room,devices) {
    const {x,y} = cursor;
    const count = Math.max(1,Math.ceil(devices.length/2));
    const h = Math.max(254,90+count*170);
    initially[itemKey('room',room.id)] = {x,y,w:roomWidth,h};
    devices.forEach((host,i) => {
      initially[itemKey('machine',host.id)] = {x:x+26+226*(i%2),y:y+58+170*Math.floor(i/2),w:208,h:140};
    });
    cursor.max = Math.max(cursor.max,y+h);
    if (x > 150) cursor = {x:45,y:cursor.max+70,max:cursor.max};
    else cursor.x += roomWidth+48;
  }
  rooms.forEach(room => roomArea(room,hosts.filter(host => allocationValue(host.id)?.room_id === room.id)));
  const unlocated = hosts.filter(host => !rooms.some(room => room.id === allocationValue(host.id)?.room_id));
  unlocated.forEach((host,i) => {
    initially[itemKey('machine',host.id)] = {x:70+250*(i%4),y:Math.max(75,cursor.max+54)+170*Math.floor(i/4),w:208,h:140};
  });
  groupList('cluster').forEach((cluster,i) => {
    const rects = hosts.filter(node => allocationValue(node.id)?.cluster_ids.includes(cluster.id))
      .map(node => initially[itemKey('machine',node.id)]).filter(Boolean);
    if (!rects.length) {
      initially[itemKey('cluster',cluster.id)] = {x:70+35*(i%5),y:24+19*i,w:220,h:130};
      return;
    }
    const pad = 13+8*(i%4);
    const left = Math.max(2,Math.min(...rects.map(r => r.x))-pad);
    const top = Math.max(2,Math.min(...rects.map(r => r.y))-pad);
    initially[itemKey('cluster',cluster.id)] = {x:left,y:top,
      w:Math.max(...rects.map(r => r.x+r.w))-left+pad,h:Math.max(...rects.map(r => r.y+r.h))-top+pad};
  });
  if (reset) allocation.coords = {};
  for (const [key,rect] of Object.entries(initially)) {
    if (allocation.coords[key]) continue;
    if (key.startsWith('room:') && intersectsRooms(key,rect)) {
      rect.x = Math.max(rect.x,...Object.entries(allocation.coords).filter(([k]) => k.startsWith('room:'))
        .map(([,other]) => other.x+other.w+48));
      const room = key.slice(5);
      hosts.filter(host => allocationValue(host.id)?.room_id === room).forEach((host,i) => {
        const item = initially[itemKey('machine',host.id)];
        item.x = rect.x+26+226*(i%2);
      });
    }
    allocation.coords[key] = rect;
  }
  for (const key of Object.keys(allocation.coords)) if (!(key in initially)) delete allocation.coords[key];
}

function intersectsRooms(key,rect) {
  return Object.entries(allocation.coords).some(([other,b]) => other.startsWith('room:') && other !== key &&
    rect.x < b.x+b.w && rect.x+rect.w > b.x && rect.y < b.y+b.h && rect.y+rect.h > b.y);
}

function canvasMove(key, x, y, original, resize=false) {
  const rect = original[key];
  if (!rect) return false;
  const value = resize ? {...rect,w:Math.max(160,Math.min(3000,rect.w+x)),h:Math.max(110,Math.min(3000,rect.h+y))}
    : {...rect,x:Math.max(0,Math.min(17000,rect.x+x)),y:Math.max(0,Math.min(17000,rect.y+y))};
  if (key.startsWith('room:')) {
    if (intersectsRooms(key,value)) return false;
    if (!resize) {
      const dx = value.x-rect.x,dy = value.y-rect.y;
      for (const host of allocationRows()) {
        const member = itemKey('machine',host.id);
        if (original[member] && allocationValue(host.id)?.room_id === key.slice(5)) {
          allocation.coords[member] = {...original[member],x:original[member].x+dx,y:original[member].y+dy};
        }
      }
    }
  }
  allocation.coords[key] = value;
  return true;
}

function positionAllocation() {
  const stage = byId('allocation-stage');
  if (!stage) return;
  const touchScale = allocation.zoom < 1 ? Math.ceil((1 / Math.max(0.4, allocation.zoom)) * 1000) / 1000 : 1;
  stage.style.setProperty('--stage-touch-scale', touchScale.toFixed(3));
  stage.style.transform = `translate(${allocation.pan.x}px,${allocation.pan.y}px) scale(${allocation.zoom})`;
  for (const element of stage.querySelectorAll('[data-canvas-box]')) {
    const box = allocation.coords[element.dataset.canvasBox];
    if (!box) continue;
    Object.assign(element.style,{left:box.x+'px',top:box.y+'px',width:box.w+'px',
      ...(element.classList.contains('allocation-frame') ? {height:box.h+'px'} : {})});
  }
  for (const path of stage.querySelectorAll('[data-canvas-line]')) {
    const group = allocation.coords[path.dataset.canvasLine];
    const card = allocation.coords[itemKey('machine',path.dataset.machine)];
    if (!card) continue;
    const viewport = byId('allocation-viewport');
    const start = group ? {x:group.x+group.w/2,y:group.y+9}
      : {x:(viewport.clientWidth-12-allocation.pan.x)/allocation.zoom,y:(50-allocation.pan.y)/allocation.zoom};
    path.setAttribute('d',`M ${start.x} ${start.y} Q ${card.x+card.w/2} ${start.y+37}, ${card.x+card.w/2} ${card.y+7}`);
  }
}

function allocationPage() {
  return `<section class="page-title"><div><p class="eyebrow">WATTLINE / ${t('allocation_canvas')}</p>${heading(t('allocation_canvas'))}</div></section>
  <section id="allocation-page" class="allocation-page ${allocation.dock ? '' : 'allocation-dock-closed'}">
    <div id="allocation-spatial" class="allocation-spatial">
      <div class="allocation-stage-head"><strong>${t('allocation_map')}</strong>
        ${allocationButton('allocation-dock-toggle','allocation_toggle_dock','aria-expanded="'+allocation.dock+'"')}
      </div>
      <div id="allocation-viewport" class="allocation-viewport"><div id="allocation-stage" class="allocation-stage"></div>
        <div id="allocation-popover" class="panel allocation-popover" hidden></div></div>
      <div id="allocation-mobile" class="allocation-mobile"></div>
    </div>
    <aside id="allocation-dock" class="panel allocation-dock">
      <section class="allocation-tools">
        <strong class="allocation-dock-title">${t('allocation_tools')}</strong>
        <div class="allocation-actions">
          ${allocationButton('allocation-lock','allocation_lock','aria-pressed="'+allocation.locked+'"')}
          ${allocationButton('allocation-lines','allocation_lines','aria-pressed="'+allocation.lines+'"')}
          ${allocationButton('allocation-out','allocation_zoom_out')}${allocationButton('allocation-in','allocation_zoom_in')}
          ${allocationButton('allocation-reset-zoom','allocation_reset_zoom')}${allocationButton('allocation-fit','allocation_fit')}
          ${allocationButton('allocation-autolayout','allocation_autolayout')}${allocationButton('allocation-refresh','allocation_refresh')}
        </div>
        <div class="allocation-actions">
          <button type="button" class="control" data-edit-group="room">${t('add_room')}</button>
          <button type="button" class="control" data-edit-group="cluster">${t('add_cluster')}</button>
          <button type="button" class="control" data-add-machine>${t('add_resource')}</button>
          <button type="button" class="control" data-people-directory>${t('people_directory')}</button>
          <button type="button" class="control" data-workspace-manage>${t('group_management')}</button>
        </div>
      </section>
      <section id="allocation-pool" class="allocation-pool"></section>
      <section id="allocation-inspector" class="allocation-inspector"></section>
    </aside>
    <p id="allocation-status" role="status" class="allocation-status"></p>
    <p data-grant-save-status="canvas" role="status" class="allocation-status" hidden></p>
    <footer id="allocation-draft" class="panel allocation-draft"></footer>
  </section>`;
}

function allocControl(kind,id,label,css='') {
  const key = itemKey(kind,id);
  return `<button type="button" class="control alloc-select ${css}" data-canvas-item="${escape(key)}"
    aria-pressed="${allocation.selected === key}" title="${escape(label)}">${escape(label)}</button>`;
}

function allocTag(field,id,name,machine) {
  return `<span class="alloc-tag ${field}"><span class="alloc-tag-name">${chipName(name)}</span>
    <button type="button" class="control alloc-detach" data-alloc-detach="${field}" data-entry="${escape(id)}"
       data-machine="${escape(machine)}" aria-label="${escape(t('allocation_detach',{name}))}">×</button></span>`;
}

const allocContains = (outer,point) => outer && point.x >= outer.x && point.x <= outer.x+outer.w
  && point.y >= outer.y && point.y <= outer.y+outer.h;
const allocCenter = rect => ({x:rect.x+rect.w/2,y:rect.y+Math.min(rect.h,116)/2});

function allocationStage() {
  const hosts = allocationRows();
  const rooms = groupList('room');
  const clusters = groupList('cluster');
  const frame = (kind,item) => `<div class="allocation-frame allocation-${kind}" data-canvas-box="${escape(itemKey(kind,item.id))}">
    ${allocControl(kind,item.id,item.name)}<i aria-hidden="true" class="alloc-resize" data-resize="${escape(itemKey(kind,item.id))}"></i></div>`;
  const related = (id,value) => {
    const selected = allocation.selected;
    return !selected || selected === itemKey('machine',id) || selected === itemKey('room',value.room_id)
      || value.cluster_ids.some(entry => selected === itemKey('cluster',entry))
      || value.person_ids.some(entry => selected === itemKey('person',entry))
      || value.task_ids.some(entry => selected === itemKey('task',entry));
  };
  const links = hosts.flatMap(host => {
    const key = itemKey('machine',host.id), box = allocation.coords[key];
    const value = allocationValue(host.id);
    const selected = allocation.selected;
    const groups = value.cluster_ids.filter(id => box && (selected === itemKey('cluster',id) || selected === key
      || !allocContains(allocation.coords[itemKey('cluster',id)],allocCenter(box)))).map(id => itemKey('cluster',id));
    if (value.room_id && selected === itemKey('room',value.room_id)) groups.push(selected);
    if ((selected?.startsWith('person:') || selected?.startsWith('task:')) && related(host.id,value)) groups.push(selected);
    return groups.map(id => `<path data-canvas-line="${escape(id)}" data-machine="${escape(host.id)}"/>`);
  });
  return rooms.map(room => frame('room',room)).join('') + clusters.map(cluster => frame('cluster',cluster)).join('')
    + (allocation.lines ? `<svg class="allocation-links" aria-hidden="true" xmlns="http://www.w3.org/2000/svg">${links.join('')}</svg>` : '')
    + hosts.map(host => {
      const id = host.id, key = itemKey('machine',id), value = allocationValue(id);
      const drafted = Object.hasOwn(allocation.draft,id);
      return `<article class="allocation-card ${drafted ? 'drafted' : ''} ${allocation.bad === id ? 'invalid' : ''} ${related(id,value) ? '' : 'dimmed'}"
          data-canvas-box="${escape(key)}" data-machine-target="${escape(id)}">
        ${allocControl('machine',id,host.name,'alloc-machine-label')}
        <div class="allocation-card-status">${status(host.status,machineStates[host.status])}${drafted ? ` <span>${t('allocation_pending')}</span>` : ''}</div>
        <div class="alloc-tags">
          ${value.cluster_ids.map(entry => allocTag('cluster_ids',entry,allocCluster(entry),id)).join('')}
          ${value.person_ids.map(entry => allocTag('person_ids',entry,allocPerson(entry),id)).join('')}
          ${value.shared ? allocTag('shared','shared',t('shared_user'),id) : ''}
          ${value.task_ids.map(entry => allocTag('task_ids',entry,allocTask(entry)?.title ?? t('allocation_task_missing'),id)).join('')}
        </div>
      </article>`;
    }).join('');
}

function allocationMobile() {
  const items = allocationRows();
  const rooms = [...groupList('room'),{id:null,name:t('no_room')}];
  return rooms.map(room => {
    const members = items.filter(row => allocationValue(row.id)?.room_id === room.id);
    return members.length ? `<section class="panel allocation-room-stack"><h3>${escape(room.name)}</h3>
      ${members.map(row => {
        const value = allocationValue(row.id);
        const people = value.shared ? t('shared_user') : value.person_ids.map(allocPerson).join(' · ') || t('unassigned');
        return `<article class="allocation-mobile-card" data-machine-target="${escape(row.id)}">
          <div class="allocation-mobile-card-head">${allocControl('machine',row.id,row.name)} <button type="button" class="control" data-allocation-edit="${escape(row.id)}">${t('allocation_edit')}</button></div>
          <p>${escape(people)}</p><small>${escape([...value.cluster_ids.map(allocCluster),
            ...value.task_ids.map(id => allocTask(id)?.title ?? t('allocation_task_missing'))].join(' · '))}</small></article>`;
      }).join('')}</section>` : '';
  }).join('') || `<p class="empty">${t('schedule_no_match')}</p>`;
}

function paintAllocation(keep=false) {
  const stage = byId('allocation-stage');
  if (!stage) return;
  allocation.pendingPaint = false;
  const focus = keep ? document.activeElement : null;
  const selector = focus?.dataset.canvasItem ? `[data-canvas-item="${CSS.escape(focus.dataset.canvasItem)}"]` : null;
  const mobile = focus?.closest('.allocation-mobile');
  const focusId = focus?.id;
  layoutAllocation();
  stage.innerHTML = allocationStage();
  byId('allocation-mobile').innerHTML = allocationMobile();
  byId('allocation-pool').innerHTML = allocationPool();
  byId('allocation-inspector').innerHTML = allocationInspector();
  byId('allocation-draft').innerHTML = allocationDraftBar();
  byId('allocation-status').textContent = allocation.message;
  window.WattlineGrants?.paintSaveStatus(document.querySelector('[data-grant-save-status="canvas"]'));
  positionAllocation();
  if (focus && !focus.isConnected) {
    const same = focusId && byId(focusId);
    (same || (selector && (mobile ? byId('allocation-mobile') : byId('allocation-page')).querySelector(selector)))?.focus({preventScroll:true});
  }
}

function allocationPersonToken(entry) {
  const key = itemKey('person',entry.id);
  return `<button type="button" class="control alloc-select alloc-person" data-canvas-item="${escape(key)}"
    aria-pressed="${allocation.selected === key}" draggable="true" title="${escape(entry.name)}">
    <span aria-hidden="true" class="alloc-avatar">${escape(Array.from(entry.name)[0])}</span><span>${chipName(entry.name)}</span></button>`;
}

function allocationPool() {
  const tasks = allocation.pool === 'tasks';
  return `<div class="seg allocation-pool-switch" role="group" aria-label="${t('allocation_tools')}">
      <button id="allocation-pool-people" type="button" aria-pressed="${!tasks}">${t('people_directory')}</button>
      <button id="allocation-pool-tasks" type="button" aria-pressed="${tasks}">${t('allocation_tasks')}</button>
    </div>
    ${tasks ? `${allocationButton('allocation-new-task','allocation_add_task')}
      <div class="alloc-pool-items">${allocation.tasks.map(entry => {
        const key = itemKey('task',entry.id);
        return `<button type="button" class="control alloc-select alloc-note" data-canvas-item="${escape(key)}"
          aria-pressed="${allocation.selected === key}" draggable="true" title="${escape(entry.title)}"><b>▸</b> ${escape(entry.title)}</button>`;
      }).join('') || `<p>${t('allocation_no_tasks')}</p>`}</div>`
    : `<div class="alloc-pool-items">${directoryPeople().map(allocationPersonToken).join('') || `<p>${t('no_people')}</p>`}</div>`}`;
}

function allocationInspector() {
  const key = allocation.selected;
  const none = `<h3>${t('allocation_inspector')}</h3><p>${t('allocation_select_help')}</p>`;
  if (!key) return none;
  const [kind,id] = key.split(':');
  let markup;
  if (kind === 'machine') {
    const host = allocationRows().find(row => row.id === id);
    if (!host) return none;
    const value = allocationValue(id);
    const assignments = value.shared ? t('shared_user') : value.person_ids.map(allocPerson).join(' · ') || t('unassigned');
    markup = `<h4>${escape(host.name)}</h4>
      <p>${t('rooms')} · ${escape(allocRoom(value.room_id))}</p>
      <p>${t('clusters')} · ${escape(value.cluster_ids.map(allocCluster).join(' · ') || t('no_cluster'))}</p>
      <p>${t('assignees')} · ${escape(assignments)}</p>
      <p>${t('allocation_tasks')} · ${escape(value.task_ids.map(entry => allocTask(entry)?.title ?? t('allocation_task_missing')).join(' · ') || '—')}</p>
      <div class="allocation-actions"><button type="button" class="control" id="allocation-inspector-edit" data-allocation-edit="${escape(id)}">${t('allocation_edit')}</button>
      <button type="button" class="control" data-manage-machine="${escape(id)}">${t('configure')}</button></div>`;
  } else if (kind === 'person' || kind === 'task') {
    const task = kind === 'task' ? allocTask(id) : null;
    if (kind === 'task' && !task) return none;
    markup = `<h4>${escape(task?.title ?? allocPerson(Number(id)))}</h4>
      ${task?.note ? `<p>${escape(task.note)}</p>` : ''}
      ${task?.owner_person_id ? `<p>${t('allocation_contact')} · ${escape(allocPerson(task.owner_person_id))}</p>` : ''}
      ${task ? allocationButton('allocation-edit-task','configure') : ''}
      <form id="allocation-quick-form">
        <label>${t('machines')} <select name="machine" required>
          ${allocationRows().map(row => `<option value="${escape(row.id)}">${escape(row.name)}</option>`).join('')}</select></label>
        <button type="submit" class="control" ${allocationRows().length ? '' : 'disabled'}>${t('allocation_attach')}</button>
      </form>`;
  } else {
    const group = groupRecord(kind,id);
    if (!group) return none;
    const members = allocationRows().filter(node => kind === 'room'
      ? allocationValue(node.id)?.room_id === id : allocationValue(node.id)?.cluster_ids.includes(id));
    markup = `<h4>${escape(group.name)}</h4><p>${escape(members.map(node => node.name).join(' · ') || '—')}</p>
      <button type="button" class="control" data-edit-group="${kind}" data-edit-id="${escape(id)}">${t('configure')}</button>`;
  }
  return `<h3>${t('allocation_inspector')}</h3>${markup}`;
}

function allocationDraftBar() {
  const items = Object.entries(allocation.draft);
  const summary = items.slice(0,4).map(([id,draft]) => {
    const name = allocationRows().find(node => node.id === id)?.name ?? id;
    const fields = Object.keys(allocationEdits(draft.base,draft.value)).map(allocationFieldName);
    return escape(name)+' · '+fields.join(' / ');
  }).join('　');
  const changesComputeAssignees = items.some(([id,draft]) =>
    allocationRows().some(row=>row.id===id && row.mode==='ssh' && !windowsHost(row))
    && ('person_ids' in allocationEdits(draft.base,draft.value)));
  return `<div><strong>${items.length ? t('allocation_draft_count',{count:items.length}) : t('allocation_no_draft')}</strong>
    ${summary ? `<p>${summary}</p>` : ''}
    ${changesComputeAssignees ? `<p>${t('grant_assignment_help')}</p>` : ''}</div><div class="allocation-actions">
    ${allocationButton('allocation-undo','allocation_undo',allocation.undo.length && !allocation.saving ? '' : 'disabled')}
    ${allocationButton('allocation-redo','allocation_redo',allocation.redo.length && !allocation.saving ? '' : 'disabled')}
    ${allocationButton('allocation-discard','allocation_discard',items.length && !allocation.saving ? '' : 'disabled')}
    <button id="allocation-save" class="control primary-control" type="button" ${items.length && !allocation.saving ? '' : 'disabled'}>${t(allocation.saving ? 'saving' : 'allocation_save')}</button>
  </div>`;
}

function allocationFieldName(field) {
  const messages = {room_id:'rooms',room:'rooms',cluster_ids:'clusters',clusters:'clusters',assignees:'assignees',
    person_ids:'assignees',shared:'shared_user',task_ids:'allocation_tasks',tasks:'allocation_tasks',
    projection:'allocation_projection',lifecycle:'allocation_projection',person_name:'people_directory'};
  return t(messages[field] ?? 'allocation_projection');
}

function allocationMessage(key) {
  allocation.message = t(key);
  if (byId('allocation-status')) byId('allocation-status').textContent = allocation.message;
}

function selectAllocation(key,focus) {
  allocation.selected = key;
  paintAllocation(true);
  if (focus?.dataset.canvasItem && !document.activeElement?.dataset.canvasItem) {
    byId('allocation-page').querySelector(`[data-canvas-item="${CSS.escape(key)}"]`)?.focus();
  }
}

function attachAllocation(id,key) {
  const value = allocationValue(id);
  if (!value || allocation.locked) {
    allocationMessage(allocation.locked ? 'allocation_layout_only' : 'allocation_bad_drop');
    return;
  }
  const [kind,entry] = key.split(':');
  if (kind === 'person') changeAllocation(id,{person_ids:[...value.person_ids,Number(entry)],shared:false});
  else if (kind === 'task') changeAllocation(id,{task_ids:[...value.task_ids,entry]});
}

function allocationChecks(items, name, selected) {
  return items.map(item => `<label class="check-label"><input type="checkbox" name="${name}" value="${escape(item.id)}"
    ${selected.includes(item.id) ? 'checked' : ''}><span>${chipName(item.name)}</span></label>`).join('') || '<p>—</p>';
}

function allocationDialog(id,title,content,actions) {
  let dialog = byId(id);
  if (!dialog) {
    dialog = document.createElement('dialog');
    dialog.id = id;
    dialog.className = 'machine-dialog allocation-dialog';
    document.body.append(dialog);
  }
  const titleId = id+'-title';
  dialog.setAttribute('aria-labelledby',titleId);
  dialog.innerHTML = `<form><h2 id="${escape(titleId)}">${escape(title)}</h2>${content}
    <p class="form-error" role="alert" hidden></p><div class="dialog-actions">${actions}</div></form>`;
  dialog.querySelector('[data-dialog-cancel]').addEventListener('click', () => dialog.close());
  dialog.showModal();
  return dialog;
}

const allocCancel = () => `<button class="control" data-dialog-cancel type="button">${t('cancel')}</button>`;
const allocConfirm = key => `<button class="control primary-control" type="submit">${t(key)}</button>`;

function openAllocationEditor(id,anchor) {
  const value = allocationValue(id);
  const host = allocationRows().find(row => row.id === id);
  if (!value || !host || allocation.saving) return;
  const dialog = allocationDialog('allocation-edit-dialog',host.name,`
    <label>${t('rooms')} <select name="room_id">${roomOptions(value.room_id)}</select></label>
    <fieldset><legend>${t('clusters')}</legend>${allocationChecks(groupList('cluster'),'cluster_ids',value.cluster_ids)}</fieldset>
    <fieldset id="allocation-editor-people"><legend>${t('assignees')}</legend>
      <label class="check-label"><input type="checkbox" name="shared" ${value.shared ? 'checked' : ''}>${t('shared_user')}</label>
      <div id="allocation-people-options">${allocationChecks(directoryPeople(),'person_ids',value.person_ids)}</div>
    </fieldset>
    <fieldset><legend>${t('allocation_tasks')}</legend>${allocationChecks(
      allocation.tasks.map(task => ({id:task.id,name:task.title})),'task_ids',value.task_ids)}</fieldset>`,allocCancel()+allocConfirm('allocation_to_draft'));
  const form = dialog.querySelector('form');
  const people = byId('allocation-people-options');
  const sync = () => {
    people.hidden = form.elements.shared.checked;
    for (const input of people.querySelectorAll('input')) input.disabled = people.hidden;
  };
  form.elements.shared.addEventListener('change',sync);
  sync();
  let submitted = false;
  dialog.addEventListener('close', () => {
    if (submitted || allocation.pendingPaint) paintAllocation(true);
    if (anchor?.isConnected) anchor.focus();
    else if (anchor?.id && byId(anchor.id)) byId(anchor.id).focus();
    else if (anchor?.dataset.allocationEdit) {
      byId('allocation-mobile')?.querySelector(`[data-allocation-edit="${CSS.escape(id)}"]`)?.focus();
    } else {
      const key = CSS.escape(itemKey('machine',id));
      const container = anchor?.closest('#allocation-mobile') ? 'allocation-mobile' : 'allocation-stage';
      byId(container)?.querySelector(`[data-canvas-item="${key}"]`)?.focus();
    }
  },{once:true});
  form.addEventListener('submit', event => {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    changeAllocation(id,{room_id:fields.get('room_id') || null, cluster_ids:fields.getAll('cluster_ids'),
      person_ids:fields.getAll('person_ids').map(Number),shared:fields.has('shared'),task_ids:fields.getAll('task_ids')},false);
    submitted = true;
    dialog.close();
  });
}

async function fetchAllocationTasks(quiet=false) {
  allocation.request?.abort();
  const controller = new AbortController();
  allocation.request = controller;
  try {
    const response = await fetch('/api/tasks',{signal:controller.signal});
    if (!response.ok) throw new Error();
    const parsed = await response.json();
    if (controller.signal.aborted) return;
    const changed = JSON.stringify(parsed) !== JSON.stringify(allocation.tasks);
    allocation.tasks = parsed;
    if (changed) {
      if (!allocation.drag && !allocation.proposal && !document.querySelector('dialog[open]')) paintAllocation(true);
      else allocation.pendingPaint = true;
    }
  } catch {
    if (!quiet && !controller.signal.aborted) allocationMessage('allocation_unavailable');
  }
}

async function writeTaskRequest(id,method,payload) {
  const response = await fetch('/api/tasks'+(id ? '/'+encodeURIComponent(id) : ''),{
    method,body:JSON.stringify(payload),headers:{'Content-Type':'application/json'},signal:AbortSignal.timeout(10000),
  });
  if (!response.ok) throw Error('task write failed');
  return response.status === 204 ? null : response.json();
}

function openTaskEditor(task) {
  const choices = directoryPeople().map(person => `<option value="${person.id}" ${task?.owner_person_id === person.id ? 'selected' : ''}>${escape(person.name)}</option>`).join('');
  const dialog = allocationDialog('allocation-task-dialog',t(task ? 'allocation_edit_task' : 'allocation_add_task'),`
    <label>${t('allocation_task_title')} <input name="title" required maxlength="60" value="${escape(task?.title || '')}"></label>
    <label>${t('allocation_note')} <input name="note" maxlength="120" value="${escape(task?.note || '')}"></label>
    <label>${t('allocation_contact')} <select name="owner_person_id"><option value="">—</option>${choices}</select></label>
    <p>${t('allocation_note_boundary')}</p>`,(task ? allocationButton('allocation-task-remove','allocation_remove_task') : '')+allocCancel()+allocConfirm('save'));
  const form = dialog.querySelector('form');
  async function run(method,body) {
    const error = form.querySelector('.form-error');
    const controls = [...form.querySelectorAll('button')];
    if (controls.some(button => button.disabled)) return;
    controls.forEach(button => button.disabled = true);
    error.hidden = true;
    try {
      const saved = await writeTaskRequest(task?.id,method,body);
      if (saved) allocation.selected = itemKey('task',saved.id);
      else allocation.selected = null;
      await fetchAllocationTasks(true);
      dialog.close();
      await refreshWorkspace();
      paintAllocation(true);
    } catch (failure) {
      error.textContent = t(failure.name === 'TimeoutError' ? 'assignment_timeout' : 'allocation_unavailable');
      error.hidden = false;
    } finally {
      controls.forEach(button => button.disabled = false);
    }
  }
  form.addEventListener('submit',event => {
    event.preventDefault();
    const data = new FormData(form);
    void run(task ? 'PUT' : 'POST',{title:data.get('title'),note:data.get('note') || null,
      owner_person_id:data.get('owner_person_id') ? Number(data.get('owner_person_id')) : null});
  });
  dialog.addEventListener('close', () => {
    if (allocation.pendingPaint && !allocation.drag && !allocation.proposal && !document.querySelector('dialog[open]')) paintAllocation(true);
  }, {once:true});
  byId('allocation-task-remove')?.addEventListener('click',event => {
    if (!event.currentTarget.hasAttribute('data-confirm')) {
      event.currentTarget.dataset.confirm = 'true';
      event.currentTarget.textContent = t('confirm_removal');
    } else void run('DELETE',{confirm:true});
  });
}

function allocationDisplay(record) {
  return `<dl><dt>${t('rooms')}</dt><dd>${escape(allocRoom(record.room_id))}</dd>
    <dt>${t('clusters')}</dt><dd>${escape(record.cluster_ids.map(allocCluster).join(' · ') || '—')}</dd>
    <dt>${t('assignees')}</dt><dd>${escape(record.shared ? t('shared_user') : record.person_ids.map(allocPerson).join(' · ') || '—')}</dd>
    <dt>${t('allocation_tasks')}</dt><dd>${escape(record.task_ids.map(id => allocTask(id)?.title ?? t('allocation_task_missing')).join(' · ') || '—')}</dd></dl>`;
}

function resolveAllocationConflicts(items) {
  const dialog = allocationDialog('allocation-conflict-dialog',t('allocation_conflict'),items.map(item => {
    const name = allocationRows().find(node => node.id === item.id)?.name ?? item.id;
    return `<article class="allocation-conflict-item"><h3>${escape(name)}</h3>
      <p>${escape(item.changed_fields.map(allocationFieldName).join(' · '))}${item.is_aba ? ' · '+t('allocation_aba') : ''}</p>
      <div class="allocation-diff"><div><strong>${t('allocation_current')}</strong>${allocationDisplay(item.current)}</div>
      <div><strong>${t('allocation_yours')}</strong>${allocationDisplay(allocation.draft[item.id].value)}</div></div></article>`;
  }).join(''),allocCancel()+allocationButton('allocation-drop-conflicts','allocation_discard_conflicts')+
    allocConfirm('allocation_overwrite'));
  byId('allocation-drop-conflicts').addEventListener('click',() => {
    for (const item of items) delete allocation.draft[item.id];
    allocation.undo = allocation.redo = [];
    dialog.close();
    paintAllocation(true);
    void refreshWorkspace().catch(() => {});
  });
  dialog.querySelector('form').addEventListener('submit',event => {
    event.preventDefault();
    for (const item of items) {
      const draft = allocation.draft[item.id];
      const changes = allocationEdits(draft.base,draft.value);
      draft.base = item.current;
      draft.value = {...item.current,...changes};
      if ('person_ids' in changes && !('shared' in changes)) draft.value.shared = false;
      if (draft.value.shared) draft.value.person_ids = [];
      if (!Object.keys(allocationEdits(draft.base,draft.value)).length) delete allocation.draft[item.id];
    }
    allocation.undo = allocation.redo = [];
    dialog.close();
    void saveAllocationDraft();
  });
  dialog.addEventListener('close', () => {
    if (allocation.pendingPaint && !allocation.drag && !allocation.proposal && !document.querySelector('dialog[open]')) paintAllocation(true);
  }, {once:true});
  dialog.querySelector('[data-dialog-cancel]').focus();
}

async function saveAllocationDraft() {
  const edits = Object.entries(allocation.draft).map(([id,draft]) => ({
    id,expected_resource_revision:draft.base.resource_revision,...allocationEdits(draft.base,draft.value),
  }));
  if (!edits.length || allocation.saving) return;
  allocation.saving = true;
  allocation.bad = null;
  paintAllocation();
  try {
    const response = await fetch('/api/allocations/batch',{
      method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({edits}),signal:AbortSignal.timeout(10000),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      if (data.detail?.code === 'allocation_conflict') resolveAllocationConflicts(data.detail.items);
      else {
        allocation.bad = data.detail?.resource ?? null;
        allocationMessage(({room_missing:'allocation_room_missing',cluster_missing:'allocation_cluster_missing',
          person_missing:'allocation_person_missing',task_missing:'allocation_task_missing',resource_missing:'allocation_resource_missing'})[data.detail?.code] ?? 'allocation_unavailable');
      }
      return;
    }
    allocation.draft = {};
    allocation.undo = allocation.redo = [];
    allocationMessage('allocation_saved');
    try { await refreshWorkspace(); } catch { allocationMessage('allocation_saved_refresh'); }
    window.WattlineGrants.reportSave('canvas',(data.resources ?? []).map(row => row.ssh_provisioning));
  } catch (error) {
    allocationMessage(error.name === 'TimeoutError' ? 'assignment_timeout' : 'allocation_unavailable');
  } finally {
    allocation.saving = false;
    paintAllocation(true);
  }
}

function hideAllocationProposal(revert) {
  const pending = allocation.proposal;
  if (!pending) return;
  if (revert) allocation.coords = pending.original;
  allocation.proposal = null;
  saveAllocationLayout();
  const pop = byId('allocation-popover');
  if (pop) pop.hidden = true;
  paintAllocation(true);
  byId('allocation-stage')?.querySelector(`[data-canvas-item="${CSS.escape(itemKey('machine',pending.id))}"]`)?.focus();
}

function allocationHits(kind,rect) {
  const point = allocCenter(rect);
  return Object.entries(allocation.coords).filter(([key,box]) => key.startsWith(kind+':') && allocContains(box,point))
    .map(([key]) => key.slice(kind.length+1));
}

function allocateDrop(drag,x,y) {
  const id = drag.key.slice(8);
  const value = allocationValue(id);
  if (!value) return;
  const oldBox = drag.original[drag.key], box = allocation.coords[drag.key];
  const beforeRoom = allocationHits('room',oldBox)[0] ?? null;
  const afterRoom = allocationHits('room',box)[0] ?? null;
  const beforeSet = new Set(allocationHits('cluster',oldBox));
  const hits = allocationHits('cluster',box);
  const roomChange = beforeRoom !== afterRoom && afterRoom !== value.room_id;
  const entered = hits.filter(entry => !beforeSet.has(entry) && !value.cluster_ids.includes(entry));
  const left = value.cluster_ids.filter(entry => beforeSet.has(entry) && !hits.includes(entry));
  if (left.length || hits.length > 1 && (entered.length || roomChange)) {
    const options = new Set(hits);
    const selected = (left.length ? value.cluster_ids.filter(id => !left.includes(id)) : value.cluster_ids);
    allocation.proposal = {id,original:drag.original};
    const pop = byId('allocation-popover');
    const bounds = byId('allocation-viewport').getBoundingClientRect();
    pop.hidden = false;
    pop.innerHTML = `<form aria-label="${t('allocation_confirm_relation')}">
      <h3>${t(left.length ? 'allocation_leave_cluster' : 'allocation_overlap')}</h3>
      <label>${t('rooms')} <select name="room_id">${roomOptions(roomChange ? afterRoom : value.room_id)}</select></label>
      <fieldset><legend>${t('clusters')}</legend>${allocationChecks(groupList('cluster').filter(
        item => options.has(item.id) || value.cluster_ids.includes(item.id)),'clusters',
        [...selected,...(hits.length === 1 ? entered : [])])}</fieldset>
      <div class="allocation-actions">${allocConfirm('allocation_to_draft')}
      ${allocationButton('allocation-keep-layout','allocation_keep_layout')}
      ${allocationButton('allocation-undo-move','allocation_restore_position')}</div></form>`;
    pop.style.left = Math.max(8,Math.min(x-bounds.left,bounds.width-pop.offsetWidth-8))+'px';
    pop.style.top = Math.max(8,Math.min(y-bounds.top,bounds.height-pop.offsetHeight-8))+'px';
    byId('allocation-keep-layout').addEventListener('click',() => {
      allocationMessage('allocation_layout_only');
      hideAllocationProposal(false);
    });
    byId('allocation-undo-move').addEventListener('click',() => hideAllocationProposal(true));
    pop.querySelector('form').addEventListener('submit',event => {
      event.preventDefault();
      const fields = new FormData(event.currentTarget);
      changeAllocation(id,{room_id:fields.get('room_id') || null,cluster_ids:fields.getAll('clusters')},false);
      hideAllocationProposal(false);
    });
    byId('allocation-keep-layout').focus();
  } else {
    if (entered.length || roomChange) changeAllocation(id,{
      ...(roomChange ? {room_id:afterRoom} : {}),cluster_ids:[...value.cluster_ids,...entered]});
    else allocationMessage('allocation_layout_only');
    saveAllocationLayout();
  }
}

function allocationStart(event) {
  if (event.button !== 0 || allocation.proposal || allocation.saving) return;
  const resize = event.target.closest('[data-resize]');
  const card = event.target.closest('[data-canvas-item]');
  if (!card && !resize && event.target.closest('[data-canvas-box],button,form')) return;
  allocation.drag = {pointer:event.pointerId,x:event.clientX,y:event.clientY,resize:Boolean(resize),
    key:resize?.dataset.resize ?? card?.dataset.canvasItem, original:allocationClone(allocation.coords),
    pan:{...allocation.pan}, moved:false, blocked:false};
}

function allocationMove(event) {
  const gesture = allocation.drag;
  if (!gesture || event.pointerId !== gesture.pointer) return;
  const dx = event.clientX-gesture.x,dy = event.clientY-gesture.y;
  if (!gesture.moved && Math.hypot(dx,dy) < 5) return;
  gesture.moved = true;
  if (event.cancelable) event.preventDefault();
  if (gesture.key) {
    gesture.blocked = !canvasMove(gesture.key,dx/allocation.zoom,dy/allocation.zoom,gesture.original,gesture.resize);
  } else allocation.pan = {x:gesture.pan.x+dx,y:gesture.pan.y+dy};
  positionAllocation();
}

function finishAllocationGesture(event,cancel=false) {
  const gesture = allocation.drag;
  if (!gesture || event && event.pointerId !== gesture.pointer) return;
  allocation.drag = null;
  if (!gesture.moved) {
    if (allocation.pendingPaint) {
      window.setTimeout(() => {
        if (state.page === 'allocate' && allocation.pendingPaint && !allocation.drag &&
            !allocation.proposal && !document.querySelector('dialog[open]')) {
          paintAllocation(true);
        }
      }, 0);
    }
    return;
  }
  allocation.skipClickUntil = performance.now()+140;
  if (cancel || gesture.blocked) {
    allocation.coords = gesture.original;
    allocation.pan = gesture.pan;
    allocationMessage(cancel ? 'allocation_restore_position' : 'allocation_room_collision');
    if (allocation.pendingPaint && !allocation.proposal && !document.querySelector('dialog[open]')) paintAllocation(true);
    else positionAllocation();
    return;
  }
  if (gesture.key?.startsWith('machine:') && !allocation.locked && !event.altKey) {
    allocateDrop(gesture,event.clientX,event.clientY);
  } else if (gesture.key) {
    allocationMessage('allocation_layout_only');
    saveAllocationLayout();
  }
  if (!allocation.proposal) paintAllocation(true);
}
document.addEventListener('pointermove',allocationMove,{passive:false});
document.addEventListener('pointerup',event => finishAllocationGesture(event));
document.addEventListener('pointercancel',event => finishAllocationGesture(event,true));
document.addEventListener('close',event => {
  if (state.page === 'allocate' && event.target instanceof HTMLDialogElement &&
      !event.target.classList.contains('allocation-dialog') &&
      allocation.pendingPaint && !allocation.drag && !allocation.proposal && !document.querySelector('dialog[open]')) {
    paintAllocation(true);
  }
},true);

function mountAllocation() {
  const root = byId('allocation-page');
  if (!root) return;
  paintAllocation();
  const viewport = byId('allocation-viewport');
  viewport.addEventListener('pointerdown',allocationStart);
  viewport.addEventListener('focusin',event => {
    if (allocation.proposal || allocation.drag || !event.target.matches('[data-canvas-item]:focus-visible')) return;
    const box = allocation.coords[event.target.dataset.canvasItem];
    if (!box) return;
    const viewportRect = viewport.getBoundingClientRect();
    const label = event.target.getBoundingClientRect();
    if (label.left >= viewportRect.left && label.right <= viewportRect.right &&
        label.top >= viewportRect.top && label.bottom <= viewportRect.bottom) return;
    allocation.pan = {x:viewport.clientWidth/2-(box.x+box.w/2)*allocation.zoom,
                      y:viewport.clientHeight/3-box.y*allocation.zoom};
    viewport.scrollTop = viewport.scrollLeft = 0;
    positionAllocation();
  });
  root.addEventListener('dragstart',event => {
    const item = event.target.closest('[draggable=true][data-canvas-item]');
    if (!item || allocation.saving) return;
    event.dataTransfer.setData('application/x-wattline-alloc',item.dataset.canvasItem);
    event.dataTransfer.effectAllowed = 'copy';
  });
  viewport.addEventListener('dragover',event => {
    if (!event.dataTransfer.types.includes('application/x-wattline-alloc')) return;
    event.preventDefault();
    const box = event.target.closest('[data-machine-target]');
    const invalid = !box || allocation.locked;
    viewport.classList.toggle('rejected-drop',invalid);
    allocation.invalidDrop = invalid;
    event.dataTransfer.dropEffect = box && !allocation.locked ? 'copy' : 'none';
  });
  viewport.addEventListener('dragleave',event => {
    if (!viewport.contains(event.relatedTarget)) viewport.classList.remove('rejected-drop');
  });
  viewport.addEventListener('drop',event => {
    const key = event.dataTransfer.getData('application/x-wattline-alloc');
    if (!key) return;
    event.preventDefault();
    viewport.classList.remove('rejected-drop');
    const box = event.target.closest('[data-machine-target]');
    if (box && !allocation.locked) attachAllocation(box.dataset.machineTarget,key);
    else allocationMessage('allocation_bad_drop');
  });
  root.addEventListener('dragend',() => {
    if (allocation.invalidDrop) allocationMessage('allocation_bad_drop');
    allocation.invalidDrop = false;
    viewport.classList.remove('rejected-drop');
  });
  root.addEventListener('submit',event => {
    if (event.target.id !== 'allocation-quick-form') return;
    event.preventDefault();
    attachAllocation(new FormData(event.target).get('machine'),allocation.selected);
  });
  root.addEventListener('click',event => {
    if (allocation.skipClickUntil > performance.now() && event.target.closest('#allocation-viewport') &&
        !event.target.closest('#allocation-popover') && event.detail !== 0) return;
    const button = event.target.closest('button');
    if (!button) {
      if (event.target === viewport || event.target.id === 'allocation-stage') selectAllocation(null);
      return;
    }
    if (button.dataset.canvasItem) selectAllocation(button.dataset.canvasItem,button);
    else if (button.dataset.allocationEdit) openAllocationEditor(button.dataset.allocationEdit,button);
    else if (button.dataset.allocDetach) {
      const {machine,allocDetach,entry} = button.dataset;
      const value = allocationValue(machine);
      if (allocDetach === 'shared') changeAllocation(machine,{shared:false});
      else changeAllocation(machine,{[allocDetach]:value[allocDetach].filter(id => String(id) !== entry)});
    } else {
      switch (button.id) {
        case 'allocation-pool-tasks': allocation.pool = 'tasks'; paintAllocation(true); break;
        case 'allocation-pool-people': allocation.pool = 'people'; paintAllocation(true); break;
        case 'allocation-lock':
          allocation.locked = !allocation.locked;
          button.setAttribute('aria-pressed',String(allocation.locked));
          allocationMessage(allocation.locked ? 'allocation_layout_only' : 'allocation_relation_mode');
          break;
        case 'allocation-lines':
          allocation.lines = !allocation.lines;
          button.setAttribute('aria-pressed',String(allocation.lines));
          paintAllocation(true);
          break;
        case 'allocation-dock-toggle':
          allocation.dock = !allocation.dock;
          button.setAttribute('aria-expanded',String(allocation.dock));
          root.classList.toggle('allocation-dock-closed',!allocation.dock);
          break;
        case 'allocation-out': allocation.zoom = Math.max(.6,allocation.zoom-.1); positionAllocation(); break;
        case 'allocation-in': allocation.zoom = Math.min(1.4,allocation.zoom+.1); positionAllocation(); break;
        case 'allocation-reset-zoom': allocation.zoom = 1; allocation.pan = {x:0,y:0}; positionAllocation(); break;
        case 'allocation-fit': {
          const rects = Object.values(allocation.coords);
          const w = Math.max(1,...rects.map(box => box.x+box.w+32));
          const h = Math.max(1,...rects.map(box => box.y+box.h+32));
          allocation.zoom = Math.min(1.4,viewport.clientWidth/w,viewport.clientHeight/h);
          allocation.pan = {x:0,y:0};
          positionAllocation();
          break;
        }
        case 'allocation-autolayout':
          layoutAllocation(true); saveAllocationLayout(); paintAllocation(true); break;
        case 'allocation-refresh':
          void refreshWorkspace().then(() => fetchAllocationTasks()).catch(() => allocationMessage('allocation_unavailable')); break;
        case 'allocation-undo': undoAllocation(); break;
        case 'allocation-redo': undoAllocation(true); break;
        case 'allocation-discard':
          allocation.draft = {}; allocation.undo = allocation.redo = []; paintAllocation(true); break;
        case 'allocation-save': void saveAllocationDraft(); break;
        case 'allocation-new-task': openTaskEditor(); break;
        case 'allocation-edit-task': openTaskEditor(allocTask(allocation.selected?.slice(5))); break;
      }
    }
  });
  void fetchAllocationTasks(true);
}

document.addEventListener('keydown',event => {
  if (state.page !== 'allocate' || document.querySelector('dialog[open]')) return;
  const key = event.key;
  if (key === 'Escape') {
    if (allocation.drag) finishAllocationGesture(null,true);
    else if (allocation.proposal) hideAllocationProposal(true);
    else if (allocation.selected) selectAllocation(null);
    else return;
    event.preventDefault();
    return;
  }
  if (event.target.matches('input,select,textarea,[contenteditable=true]')) return;
  if ((event.ctrlKey || event.metaKey) && key.toLowerCase() === 'z') {
    event.preventDefault();
    undoAllocation(event.shiftKey);
    return;
  }
  if (allocation.drag || allocation.proposal || event.altKey || event.ctrlKey || event.metaKey) return;
  const box = event.target.closest('[data-canvas-item]');
  const chosen = box?.dataset.canvasItem ?? allocation.selected;
  if (key.toLowerCase() === 'm' && chosen?.startsWith('machine:')) {
    event.preventDefault();
    openAllocationEditor(chosen.slice(8),box);
    return;
  }
  if (!box?.closest('#allocation-stage') || !key.startsWith('Arrow')) return;
  const offset = event.shiftKey ? 60 : 20;
  const delta = {ArrowLeft:[-offset,0],ArrowRight:[offset,0],ArrowUp:[0,-offset],ArrowDown:[0,offset]}[key];
  if (!delta) return;
  event.preventDefault();
  if (canvasMove(chosen,...delta,allocationClone(allocation.coords))) {
    positionAllocation();
    saveAllocationLayout();
    allocationMessage('allocation_layout_only');
  } else allocationMessage('allocation_room_collision');
});
