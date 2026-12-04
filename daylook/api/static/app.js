'use strict';
const $ = id => document.getElementById(id);
const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const categories = {coding:'Coding', research:'Research & learning', writing:'Writing', planning:'Planning', meeting:'Meetings', communication:'Communication', review:'Review', entertainment:'Entertainment', social:'Social', break:'Break', other:'Unclassified'};
const colors = {coding:'#568165',research:'#58869a',writing:'#9c8064',planning:'#7e859f',meeting:'#9480a5',communication:'#b09a54',review:'#608c8c',entertainment:'#ba8b78',social:'#b48093',break:'#a3aaa0',other:'#909b94'};
const isoDate = (d = new Date()) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
const duration = seconds => seconds < 60 ? `${Math.round(seconds)}s` : seconds < 3600 ? `${Math.floor(seconds / 60)}m` : `${Math.floor(seconds / 3600)}h ${Math.floor(seconds % 3600 / 60)}m`;
function timeRange(start, end) {
  const withSeconds = start.slice(17, 19) !== '00' || end.slice(17, 19) !== '00';
  const width = withSeconds ? 19 : 16;
  const endTime = end.slice(0, 10) !== start.slice(0, 10)
    ? (withSeconds ? '24:00:00' : '24:00')
    : end.slice(11, width);
  return `${start.slice(11, width)}–${endTime}`;
}
let selectedDate = isoDate();
let day = null;
let capture = {};
let editId = null;
let originalTimes = null;
let requestId = 0;
let refreshing = false;

async function api(path, method = 'GET', data) {
  const response = await fetch(path, {method, headers: data === undefined ? {} : {'Content-Type':'application/json'}, body: data === undefined ? undefined : JSON.stringify(data)});
  if (!response.ok) {
    let body; try { body = await response.json(); } catch { body = {}; }
    const detail = typeof body.detail === 'string' ? body.detail : 'The request could not be completed.';
    throw new Error(detail);
  }
  return response.json();
}
function notice(message) { $('notice').textContent = message; $('notice').hidden = !message; }
function titleFor(date) { return date === isoDate() ? 'Today' : new Date(date + 'T12:00:00').toLocaleDateString(undefined, {month:'long',day:'numeric'}); }
async function loadDay(date = selectedDate) {
  const id = ++requestId; selectedDate = date; $('date-picker').value = date;
  $('day-title').textContent = titleFor(date); $('breadcrumb-date').textContent = titleFor(date);
  $('date-caption').textContent = new Date(date + 'T12:00:00').toLocaleDateString(undefined, {weekday:'long',year:'numeric',month:'long',day:'numeric'}).toUpperCase();
  $('export-button').href = `/journal/${date}/export`;
  $('today-button').classList.toggle('active', date === isoDate());
  try {
    const result = await api(`/journal/${date}/hours`);
    if (id !== requestId) return;
    day = result; renderDay(); await loadHistory();
  } catch (error) { if(id === requestId) notice(`Could not open the journal: ${error.message}`); }
}
async function loadHistory() {
  const result = await api('/journal/dates');
  $('history').innerHTML = result.dates.filter(date => date !== isoDate()).slice(0, 90).map(date => `<button class="history-day${date === selectedDate ? ' active' : ''}" data-date="${escapeHTML(date)}">${escapeHTML(new Date(date+'T12:00:00').toLocaleDateString(undefined,{month:'short',day:'numeric',weekday:'short'}))}</button>`).join('') || '<p class="quiet" style="padding:0 12px">Your saved days appear here.</p>';
}
function renderDay() {
  if (!day) return;
  const openHours = new Set([...document.querySelectorAll('.hour[open]')].map(el => Number(el.dataset.hour)));
  const firstRender = !document.querySelector('.hour');
  $('total-time').textContent = duration(day.tracked_seconds);
  const main = Object.entries(day.time_by_category).sort((a,b) => b[1]-a[1])[0];
  $('main-activity').textContent = main ? (categories[main[0]] || main[0]) : '—';
  $('main-time').textContent = main ? `${duration(main[1])} of recorded activity` : 'Waiting for your first activity';
  $('app-count').textContent = Object.keys(day.time_by_app).length;
  $('update-time').textContent = day.updated_at ? `Last saved ${new Date(day.updated_at).toLocaleTimeString(undefined,{hour:'2-digit',minute:'2-digit'})}` : 'Updates automatically each minute';
  $('day-strip').innerHTML = day.hours.map(h => `<button title="${String(h.hour).padStart(2,'0')}:00 · ${duration(h.tracked_seconds)} recorded" aria-label="Go to hour ${h.hour}" data-hour="${h.hour}" style="--fill:${h.tracked_seconds/36}%"></button>`).join('');
  const query = $('search').value.trim().toLowerCase();
  const populated = day.hours.filter(h => h.entries.length);
  if (!populated.length && !$('show-empty').checked) {
    $('timeline').innerHTML = `<div class="empty"><h3>${selectedDate === isoDate() ? 'Your day starts here.' : 'No activity recorded on this day.'}</h3><p>${selectedDate === isoDate() ? 'Start recording and continue your work. Your tasks will appear here automatically, grouped by hour.' : 'Unrecorded time stays empty. You can add an activity you remember.'}</p><button id="empty-action" class="primary">${selectedDate === isoDate() ? (capture.running ? 'Update timeline' : 'Start recording') : '+ Add activity'}</button></div>`;
    return;
  }
  const first = populated[0]?.hour ?? 0, last = populated.at(-1)?.hour ?? 23;
  let hours = day.hours.filter(h => $('show-empty').checked || (h.hour >= first && h.hour <= last));
  if (query) hours = hours.filter(h => h.entries.some(b => `${b.label} ${b.app_name} ${b.category} ${b.detail}`.toLowerCase().includes(query)));
  $('timeline').innerHTML = hours.map(hour => {
    const entries = hour.entries.filter(b => !query || `${b.label} ${b.app_name} ${b.category} ${b.detail}`.toLowerCase().includes(query));
    const lead = [...entries].sort((a,b) => b.duration_seconds-a.duration_seconds)[0];
    const apps = [...new Set(entries.map(b => b.app_name || 'Manual entry'))];
    const expanded = openHours.has(hour.hour) || firstRender && hour.entries.length;
    return `<details class="hour" data-hour="${hour.hour}" id="hour-${hour.hour}" ${expanded?'open':''}><summary><span class="hour-time">${String(hour.hour).padStart(2,'0')}:00–${String(hour.hour+1).padStart(2,'0')}:00</span><div><div class="hour-title">${lead ? escapeHTML(lead.label) : 'No recorded activity'}</div><div class="hour-meta">${lead ? `${duration(hour.tracked_seconds)} recorded · ${escapeHTML(apps.join(', '))}` : 'This hour has no recorded evidence.'}</div></div></summary><div class="hour-body">${entries.map(b => `<button class="entry" data-id="${b.id}" style="--category:${colors[b.category] || colors.other}"><span class="entry-color"></span><span><span class="entry-label">${escapeHTML(b.label)}</span><span class="entry-meta">${timeRange(b.start, b.end)} · ${escapeHTML(b.app_name || 'Manual entry')} <span class="badge">${escapeHTML(categories[b.category] || b.category)}</span>${b.manual?' · Edited by you':''}</span></span><span class="entry-duration">${duration(b.duration_seconds)} ↗</span></button>`).join('')}${hour.untracked_seconds ? `<p class="untracked">${duration(hour.untracked_seconds)} without recorded activity${selectedDate===isoDate() && hour.hour >= new Date().getHours()?' · includes time still ahead':''}</p>`:''}</div></details>`;
  }).join('') || '<div class="empty"><h3>No matching tasks</h3><p>Try a different task name or app.</p></div>';
}
async function refreshStatus() {
  try {
    const [status, health] = await Promise.all([api('/capture/status'), api('/health')]);
    capture = status;
    const state = status.health?.state;
    const paused = status.paused || status.auto_paused || status.screen_off || status.system_sleep
      || state === 'excluded' || state === 'no_window';
    let label = 'Not recording';
    if (status.stopping) label = 'Stopping…';
    else if (state === 'permission_required') label = 'Permission needed';
    else if (status.paused) label = 'Paused by you';
    else if (state === 'excluded' && status.running) label = 'Excluded app · paused';
    else if (state === 'no_window' && status.running) label = 'Waiting for a window';
    else if (status.screen_off || status.system_sleep) label = 'Screen off · paused';
    else if (status.auto_paused) label = 'Idle · paused';
    else if (status.running) label = status.health?.running ? 'Recording' : 'Starting…';
    $('capture-status').innerHTML = `<i class="status-dot ${!status.running?'stopped':paused?'paused':''}"></i>${label}`;
    $('record-button').textContent = status.running ? 'Stop' : 'Start recording';
    $('pause-button').hidden = !status.running || status.stopping || state === 'permission_required';
    $('pause-button').textContent = status.paused ? 'Resume' : 'Pause';
    $('timeline-note').textContent = health.processing.running ? 'Updating your journal…' : health.pending_events ? `${health.pending_events} samples waiting · updates automatically` : 'Tasks within each clock hour';
    if (state === 'permission_required') notice('Enable Daylook in System Settings → Privacy & Security → Screen & System Audio Recording. Reopen Daylook if macOS asks.');
    else if (status.error) notice(status.error);
    else if (status.blind) notice('Screen capture appears blocked. Check Screen Recording permission in System Settings.');
    else if (health.processing.error) notice(`Journal update failed: ${health.processing.error}. Your pending recordings are retained.`);
    else if (!health.ocr.available || health.ocr.error) notice('Text recognition is unavailable. Tasks currently use app names and window titles. ' + (health.ocr.error || ''));
    else if ($('notice').dataset.captureNotice === 'true') notice('');
    $('notice').dataset.captureNotice = String(Boolean(
      state === 'permission_required' || status.error || status.blind ||
      health.processing.error || !health.ocr.available || health.ocr.error
    ));
    return health;
  } catch (error) { notice('Daylook is not responding. Open the Mac app again to reconnect.'); }
}
async function startRecording() {
  $('confirm-start').disabled = true;
  try { await api('/capture/start','POST',{}); $('start-dialog').close(); notice(''); await refreshStatus(); }
  catch(error) { notice(error.message); $('start-dialog').close(); }
  finally { $('confirm-start').disabled = false; }
}
async function recordAction() {
  if (capture.running) { try { await api('/capture/stop','POST'); await refreshStatus(); await updateJournal(); } catch(error) { notice(error.message); } }
  else $('start-dialog').showModal();
}
async function updateJournal() {
  if (refreshing) return;
  refreshing = true; $('refresh-button').disabled = true; $('refresh-button').textContent = 'Updating…';
  try { await api('/process','POST'); await loadDay(); await refreshStatus(); }
  catch(error) { notice(`Update failed: ${error.message}`); }
  finally { refreshing = false; $('refresh-button').disabled = false; $('refresh-button').textContent = 'Update'; }
}
async function openSettings() {
  try {
    const s = await api('/settings');
    $('auto-start').checked=s.auto_start_capture; $('login-start').checked=s.launch_at_login;
    $('local-model').checked=s.local_model_enabled; $('excluded-apps').value=s.excluded_apps.join('\n'); $('retention').value=s.screenshot_retention_days;
    $('settings-dialog').showModal(); await refreshModel();
  } catch(error) { notice(error.message); }
}
async function refreshModel() {
  try {
    const model = await api('/model/status');
    $('model-status').textContent = !model.available ? 'Ollama is not running. Install or open it to use the small model. Basic classification remains available.' : model.installed ? `Model installed. ${model.state === 'classifying' ? 'Classifying…' : 'Ready when enabled.'}${model.last_seconds ? ` Last inference: ${model.last_seconds}s.` : ''}${model.error ? ` Last error: ${model.error}`:''}` : 'Ollama is ready. Download the model once to enable task suggestions.';
    $('download-model').disabled = !model.available || model.installed || model.state !== 'idle';
  } catch(error) { $('model-status').textContent = error.message; }
}
async function openEditor(id = null) {
  editId = id;
  try {
    let b = null;
    if (id !== null) { const stored = await api(`/journal/${selectedDate}`); b = stored.blocks.find(b => b.id === id); if(!b) throw new Error('This entry changed. Reload the day and try again.'); }
    const form = $('edit-form'); form.reset();
    form.elements.category.innerHTML=Object.entries(categories).map(([value,label])=>`<option value="${value}">${label}</option>`).join('');
    for (const key of ['label','category','app_name','detail']) form.elements[key].value=b?.[key] || (key==='category'?'other':'');
    form.elements.start.value = b ? b.start.slice(11, 19) : '09:00';
    form.elements.end.value = b ? b.end.slice(11, 19) : '09:30';
    originalTimes = {start: form.elements.start.value, end: form.elements.end.value};
    $('edit-heading').textContent = b ? 'Edit activity' : 'Add activity'; $('delete-entry').hidden=!b; $('edit-error').textContent='';
    $('edit-dialog').showModal(); form.elements.label.focus();
  } catch(error) { notice(error.message); }
}
$('edit-form').addEventListener('submit', async e => {
  e.preventDefault();
  const data = Object.fromEntries(new FormData(e.target));
  if (editId !== null) {
    // Label-only corrections must preserve the recorded time, including seconds.
    if (data.start === originalTimes.start) delete data.start;
    if (data.end === originalTimes.end) delete data.end;
  }
  if (['00:00', '00:00:00'].includes(data.end)) {
    data.end = '24:00';
  }
  const submit = e.target.querySelector('[type=submit]'); submit.disabled=true;
  try { await api(`/journal/${selectedDate}/blocks${editId===null?'':'/'+editId}`, editId===null?'POST':'PATCH', data); $('edit-dialog').close(); await loadDay(); }
  catch(error) { $('edit-error').textContent=error.message; }
  finally { submit.disabled=false; }
});
$('delete-entry').addEventListener('click', async () => {
  if (!confirm('Delete this activity from your journal?')) return;
  try { await api(`/journal/${selectedDate}/blocks/${editId}`,'DELETE'); $('edit-dialog').close(); await loadDay(); }
  catch(error) { $('edit-error').textContent=error.message; }
});
$('save-settings').addEventListener('click', async () => {
  $('save-settings').disabled=true;
  try {
    const result=await api('/settings','POST',{auto_start_capture:$('auto-start').checked,launch_at_login:$('login-start').checked,local_model_enabled:$('local-model').checked,excluded_apps:$('excluded-apps').value.split('\n').map(v=>v.trim()).filter(Boolean),screenshot_retention_days:Number($('retention').value)});
    $('settings-dialog').close(); notice(result.launch_at_login && result.login_item_applied===false ? 'Settings saved. Automatic login requires the packaged Mac app in Applications.' : 'Settings saved.');
  } catch(error) { $('model-status').textContent=error.message; }
  finally { $('save-settings').disabled=false; }
});
$('download-model').addEventListener('click', async () => {
  $('download-model').disabled=true; $('model-status').textContent='Downloading the local model. This can take several minutes. Recording can continue.';
  try { await api('/model/download','POST'); await refreshModel(); }
  catch(error) { $('model-status').textContent=`Download failed: ${error.message}`; $('download-model').disabled=false; }
});
$('timeline').addEventListener('click', e => {const entry=e.target.closest('[data-id]'); if(entry)openEditor(Number(entry.dataset.id)); if(e.target.id==='empty-action') selectedDate!==isoDate()?openEditor():capture.running?updateJournal():recordAction();});
$('day-strip').addEventListener('click', e => {const el=e.target.closest('[data-hour]');if(!el)return;$('show-empty').checked=true;renderDay();const hour=$('hour-'+el.dataset.hour);hour.open=true;hour.scrollIntoView({behavior:'smooth',block:'center'});});
$('history').addEventListener('click',e=>{const el=e.target.closest('[data-date]');if(el)loadDay(el.dataset.date);});
$('today-button').addEventListener('click',()=>loadDay(isoDate()));
$('date-picker').addEventListener('change', e=>{if(e.target.value)loadDay(e.target.value);});
for(const [id,delta] of [['previous-day',-1],['next-day',1]]) $(id).addEventListener('click',()=>{const d=new Date(selectedDate+'T12:00:00');d.setDate(d.getDate()+delta);loadDay(isoDate(d));});
$('search').addEventListener('input',renderDay);$('show-empty').addEventListener('change',renderDay);
$('record-button').addEventListener('click',recordAction);$('confirm-start').addEventListener('click',startRecording);
$('pause-button').addEventListener('click',async()=>{try{await api('/capture/'+(capture.paused?'resume':'pause'),'POST');await refreshStatus();}catch(error){notice(error.message);}});
$('refresh-button').addEventListener('click',updateJournal);$('settings-button').addEventListener('click',openSettings);
$('add-button').addEventListener('click',()=>openEditor());$('close-edit').addEventListener('click',()=>$('edit-dialog').close());
const mobileSettings=document.createElement('button');mobileSettings.textContent='Settings';mobileSettings.addEventListener('click',openSettings);document.querySelector('footer').append(mobileSettings);
async function poll(){await refreshStatus();if(!document.querySelector('dialog[open]')&&!document.hidden)await loadDay();}
loadDay();refreshStatus();setInterval(poll,15000);
if (new URLSearchParams(location.search).has('settings')) openSettings();
