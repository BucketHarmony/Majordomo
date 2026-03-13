/**
 * Tab 1: Event Stream — live event log with filters and LOD drill modal.
 * Loads newest events initially, fills viewport, lazy-loads older on scroll.
 */

import { api, toast } from './api.js';
import { escHtml, renderMarkdown, looksLikeMarkdown } from './utils.js';

// Small eye-brain SVG icon for LLM audit
export const LLM_ICON_SVG = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>`;

const PAGE_SIZE = 50;

let pollTimer = null;
let lastTimestamp = null;   // newest seen — for polling new events
let oldestTimestamp = null;  // oldest rendered — for loading older events
let paused = false;
let autoScroll = true;
let loadingOlder = false;
let noMoreOlder = false;
let suppressScrollLoad = false;  // suppress lazy-load during programmatic scroll

const SOURCES = ['sensor','human','prime_agent','watcher','memory_curator','heartbeat','scheduler','llm_gateway'];
const TYPES = ['sensor_reading','message','response','assessment','memory_decision','pulse','scheduled_wake','llm_call','observation','question','task','reflection','recall_query'];
const PRIORITIES = ['routine','notable','urgent'];

export function initEventStream() {
  const panel = document.getElementById('tab-events');
  panel.innerHTML = `
    <div class="toolbar">
      <select id="es-source"><option value="">All Sources</option>${SOURCES.map(s => `<option value="${s}">${s}</option>`).join('')}</select>
      <select id="es-type"><option value="">All Types</option>${TYPES.map(t => `<option value="${t}">${t}</option>`).join('')}</select>
      <select id="es-priority"><option value="">All Priorities</option>${PRIORITIES.map(p => `<option value="${p}">${p}</option>`).join('')}</select>
      <div style="flex:1"></div>
      <label style="font-size:12px;color:var(--text-dim);display:flex;align-items:center;gap:4px">
        <input type="checkbox" id="es-autoscroll" checked> Auto-scroll
      </label>
      <button id="es-pause" class="btn btn-sm">${paused ? 'Resume' : 'Pause'}</button>
      <button id="es-refresh" class="btn btn-sm btn-primary">Refresh</button>
    </div>
    <div class="table-wrap" id="es-table-wrap">
      <table class="event-table">
        <thead>
          <tr>
            <th style="width:50px">Pri</th>
            <th style="width:160px">Timestamp</th>
            <th style="width:120px">Source</th>
            <th style="width:130px">Type</th>
            <th>Summary (LOD 0)</th>
          </tr>
        </thead>
        <tbody id="es-tbody"></tbody>
      </table>
      <div id="es-load-sentinel" class="lazy-load-sentinel hidden">
        <span class="dim" style="font-size:11px">Loading older events...</span>
      </div>
    </div>
  `;

  document.getElementById('es-pause').addEventListener('click', togglePause);
  document.getElementById('es-refresh').addEventListener('click', fullRefresh);
  document.getElementById('es-autoscroll').addEventListener('change', (e) => { autoScroll = e.target.checked; });
  document.getElementById('es-source').addEventListener('change', fullRefresh);
  document.getElementById('es-type').addEventListener('change', fullRefresh);
  document.getElementById('es-priority').addEventListener('change', fullRefresh);

  // Lazy-load on scroll near bottom (table shows newest on top, older at bottom)
  const wrap = document.getElementById('es-table-wrap');
  let scrollRAF = null;
  wrap.addEventListener('scroll', () => {
    if (scrollRAF) return;
    scrollRAF = requestAnimationFrame(() => {
      scrollRAF = null;
      if (loadingOlder || noMoreOlder || suppressScrollLoad) return;
      // Only trigger when user has scrolled down from the top (not auto-scroll position)
      if (wrap.scrollTop < 50) return;
      const nearBottom = wrap.scrollHeight - wrap.scrollTop - wrap.clientHeight < 300;
      if (nearBottom) loadOlderEvents();
    });
  });
}

function togglePause() {
  paused = !paused;
  document.getElementById('es-pause').textContent = paused ? 'Resume' : 'Pause';
  if (paused) clearInterval(pollTimer);
  else startEventPolling();
}

async function fullRefresh() {
  lastTimestamp = null;
  oldestTimestamp = null;
  noMoreOlder = false;
  loadingOlder = false;
  document.getElementById('es-tbody').innerHTML = '';
  document.getElementById('es-load-sentinel').classList.add('hidden');
  document.getElementById('es-load-sentinel').innerHTML =
    '<span class="dim" style="font-size:11px">Loading older events...</span>';
  await fetchEvents();
}

function buildFilterParams() {
  const source = document.getElementById('es-source').value;
  const type = document.getElementById('es-type').value;
  const priority = document.getElementById('es-priority').value;
  const params = new URLSearchParams();
  params.set('lod', '0');
  if (source) params.set('source', source);
  if (type) params.set('type', type);
  if (priority) params.set('priority', priority);
  return params;
}

// Fetch newest events (initial load + polling)
async function fetchEvents() {
  try {
    const params = buildFilterParams();
    const incremental = lastTimestamp !== null;

    if (incremental) {
      // Polling: get new events since last seen
      params.set('since', lastTimestamp);
      params.set('order', 'asc');
      params.set('limit', '50');
    } else {
      // Initial load: get newest PAGE_SIZE
      params.set('order', 'desc');
      params.set('limit', String(PAGE_SIZE));
    }

    const events = await api.get(`/bus/log?${params}`);
    if (!events.length) return;

    const tbody = document.getElementById('es-tbody');

    // Sort ascending by timestamp for consistent processing
    events.sort((a, b) => new Date(a.timestamp) - new Date(b.timestamp));

    // Deduplicate against existing rows
    const existingIds = new Set();
    tbody.querySelectorAll('tr[data-id]').forEach(row => existingIds.add(row.dataset.id));

    for (const ev of events) {
      if (existingIds.has(ev.id)) continue;
      const tr = buildEventRow(ev, incremental);
      tbody.prepend(tr);  // newest on top

      // Track oldest timestamp for lazy-load
      if (!oldestTimestamp || new Date(ev.timestamp) < new Date(oldestTimestamp)) {
        oldestTimestamp = ev.timestamp;
      }
    }

    // Update newest timestamp for polling
    const newest = events[events.length - 1];
    if (newest) lastTimestamp = newest.timestamp;

    // Auto-scroll to top only if user is already near the top
    const wrap = document.getElementById('es-table-wrap');
    if (autoScroll && wrap.scrollTop < 100) {
      suppressScrollLoad = true;
      wrap.scrollTop = 0;
      requestAnimationFrame(() => { suppressScrollLoad = false; });
    }

    // After initial load, fill the viewport so user sees a full page
    if (!incremental) fillViewport();
  } catch (err) {
    // silent on poll errors
  }
}

// Lazy-load older events when scrolling down
async function loadOlderEvents() {
  if (loadingOlder || noMoreOlder || !oldestTimestamp) return;
  loadingOlder = true;
  const sentinel = document.getElementById('es-load-sentinel');
  sentinel.classList.remove('hidden');

  try {
    const params = buildFilterParams();
    params.set('until', oldestTimestamp);
    params.set('order', 'desc');
    params.set('limit', String(PAGE_SIZE));

    const events = await api.get(`/bus/log?${params}`);

    if (!events.length || events.length <= 1) {
      // <= 1 because 'until' is inclusive, the oldest we have may come back
      noMoreOlder = true;
      sentinel.innerHTML = '<span class="dim" style="font-size:11px">No older events</span>';
      return;
    }

    const tbody = document.getElementById('es-tbody');
    const existingIds = new Set();
    tbody.querySelectorAll('tr[data-id]').forEach(row => existingIds.add(row.dataset.id));

    // Sort ascending so we process oldest last (it gets appended at bottom)
    events.sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));

    let added = 0;
    for (const ev of events) {
      if (existingIds.has(ev.id)) continue;
      const tr = buildEventRow(ev, false);
      tbody.appendChild(tr);  // older events go to bottom
      added++;

      if (!oldestTimestamp || new Date(ev.timestamp) < new Date(oldestTimestamp)) {
        oldestTimestamp = ev.timestamp;
      }
    }

    if (added === 0) {
      noMoreOlder = true;
      sentinel.innerHTML = '<span class="dim" style="font-size:11px">No older events</span>';
    } else {
      sentinel.classList.add('hidden');
    }
  } catch (err) {
    sentinel.innerHTML = '<span class="dim" style="font-size:11px;color:var(--red)">Error loading</span>';
  } finally {
    loadingOlder = false;
  }
}

// Fill viewport after initial load so the user sees a full page of events
async function fillViewport() {
  const wrap = document.getElementById('es-table-wrap');
  // Load pages until the content overflows the viewport or we run out
  while (!noMoreOlder && wrap.scrollHeight <= wrap.clientHeight + 100) {
    await loadOlderEvents();
  }
}

function buildEventRow(ev, flash) {
  const isLlm = ev.type === 'llm_call' || ev.source === 'llm_gateway';
  const llmIcon = isLlm
    ? `<button class="llm-audit-btn" title="View full LLM context (prompt, system, response)">${LLM_ICON_SVG}</button>`
    : '';
  const thumbHtml = ev.snapshot_url
    ? `<img class="es-thumb" src="${escHtml(ev.snapshot_url)}" alt="" loading="lazy" onerror="this.style.display='none'">`
    : '';
  const tr = document.createElement('tr');
  tr.dataset.id = ev.id;
  if (flash) tr.classList.add('flash');
  tr.innerHTML = `
    <td><span class="priority-dot ${ev.priority}"></span></td>
    <td class="ts">${fmtTime(ev.timestamp)}</td>
    <td><span class="source-badge ${ev.source}">${ev.source}</span></td>
    <td><span class="type-badge">${ev.type}</span>${llmIcon}</td>
    <td class="es-summary-cell">${thumbHtml}${escHtml(String(ev.data ?? ''))}</td>
  `;
  tr.addEventListener('click', () => openLodModal(ev.id, isLlm ? 2 : 0));
  return tr;
}

// === LOD Modal ===

let modalEventId = null;

export async function openLodModal(eventId, initialLod = 0) {
  modalEventId = eventId;
  document.getElementById('modal-overlay').classList.remove('hidden');
  document.getElementById('modal-title').textContent = `Event ${eventId.substring(0, 8)}...`;

  // Reset tab state — highlight the initial LOD tab
  document.querySelectorAll('.modal-tab').forEach(t => {
    t.classList.toggle('active', parseInt(t.dataset.lod) === initialLod);
  });
  // Attach click handlers (idempotent via replacement)
  document.querySelectorAll('.modal-tab').forEach(tab => {
    tab.onclick = () => {
      document.querySelectorAll('.modal-tab').forEach(t => t.classList.remove('active'));
      tab.classList.add('active');
      loadLod(eventId, parseInt(tab.dataset.lod));
    };
  });

  await loadLod(eventId, initialLod);
}

async function loadLod(eventId, lod) {
  const body = document.getElementById('modal-body');
  body.innerHTML = '<div class="dim">Loading...</div>';
  try {
    const ev = await api.get(`/bus/event/${eventId}?lod=${lod}`);
    const data = ev.data;

    // Snapshot image (sensor events) — onerror hides if expired from ring buffer
    const snapshotHtml = ev.snapshot_url
      ? `<div class="lod-snapshot"><img src="${escHtml(ev.snapshot_url)}" alt="Snapshot" loading="lazy" onerror="this.parentElement.innerHTML='<span class=\\'dim\\' style=\\'font-size:11px\\'>Snapshot expired</span>'"></div>`
      : '';

    if (data === null || data === undefined) {
      body.innerHTML = snapshotHtml + '<div class="dim">No data at this LOD level</div>';
    } else if (typeof data === 'string') {
      if (looksLikeMarkdown(data)) {
        body.innerHTML = snapshotHtml + `<div class="lod-split">
          <div class="lod-tree-pane"><pre>${escHtml(data)}</pre></div>
          <div class="lod-md-pane"><div class="lod-md-content chat-bubble agent">${renderMarkdown(data)}</div></div>
        </div>`;
      } else {
        body.innerHTML = snapshotHtml + `<pre>${escHtml(data)}</pre>`;
      }
    } else {
      body.innerHTML = snapshotHtml;
      renderJsonTree(body, data);
    }
  } catch (err) {
    body.innerHTML = `<div class="dim" style="color:var(--red)">Error: ${escHtml(err.message)}</div>`;
  }
}

// === JSON Tree with Markdown Preview ===

function renderJsonTree(container, data) {
  // Check if any string value contains markdown
  const hasMarkdown = findMarkdownFields(data).length > 0;

  if (hasMarkdown) {
    container.innerHTML = `<div class="lod-split">
      <div class="lod-tree-pane"></div>
      <div class="lod-md-pane">
        <div class="lod-md-placeholder dim">Click a highlighted field to preview markdown</div>
      </div>
    </div>`;
    const treePane = container.querySelector('.lod-tree-pane');
    const mdPane = container.querySelector('.lod-md-pane');
    treePane.appendChild(buildTreeNode(data, '', mdPane));
  } else {
    // No markdown — just show collapsible tree
    container.innerHTML = '';
    const wrap = document.createElement('div');
    wrap.className = 'lod-tree-solo';
    wrap.appendChild(buildTreeNode(data, ''));
    container.appendChild(wrap);
  }
}

function findMarkdownFields(obj) {
  const fields = [];
  if (typeof obj === 'string') {
    if (looksLikeMarkdown(obj)) fields.push(obj);
    return fields;
  }
  if (obj && typeof obj === 'object') {
    for (const [k, v] of Object.entries(obj)) {
      if (typeof v === 'string' && looksLikeMarkdown(v)) {
        fields.push({ key: k, value: v });
      } else if (v && typeof v === 'object') {
        fields.push(...findMarkdownFields(v));
      }
    }
  }
  return fields;
}

function buildTreeNode(value, key, mdPane) {
  const wrap = document.createElement('div');
  wrap.className = 'jtree-node';

  if (value === null) {
    wrap.innerHTML = formatLeaf(key, '<span class="jtree-null">null</span>');
    return wrap;
  }

  if (typeof value === 'boolean') {
    wrap.innerHTML = formatLeaf(key, `<span class="jtree-bool">${value}</span>`);
    return wrap;
  }

  if (typeof value === 'number') {
    wrap.innerHTML = formatLeaf(key, `<span class="jtree-num">${value}</span>`);
    return wrap;
  }

  if (typeof value === 'string') {
    if (looksLikeMarkdown(value)) {
      const line = document.createElement('div');
      line.className = 'jtree-leaf jtree-md-field';
      line.innerHTML = `${key ? `<span class="jtree-key">${escHtml(key)}</span><span class="jtree-colon">: </span>` : ''}` +
        `<span class="jtree-str jtree-md-trigger">"${escHtml(truncate(value, 80))}"</span>` +
        `<span class="jtree-md-badge">MD</span>`;
      line.addEventListener('click', (e) => {
        e.stopPropagation();
        if (mdPane) showMarkdownPreview(mdPane, value);
        // highlight active
        wrap.closest('.lod-tree-pane')?.querySelectorAll('.jtree-md-field.active')
          .forEach(el => el.classList.remove('active'));
        line.classList.add('active');
      });
      wrap.appendChild(line);
      // auto-preview first markdown field found
      if (mdPane && !mdPane.querySelector('.lod-md-content')) {
        showMarkdownPreview(mdPane, value);
        line.classList.add('active');
      }
      return wrap;
    }

    wrap.innerHTML = formatLeaf(key, `<span class="jtree-str">"${escHtml(truncate(value, 120))}"</span>`);
    return wrap;
  }

  // Object or Array
  const isArray = Array.isArray(value);
  const entries = Object.entries(value);
  const bracket = isArray ? ['[', ']'] : ['{', '}'];

  const header = document.createElement('div');
  header.className = 'jtree-branch';
  header.innerHTML = `<span class="jtree-toggle">&#9654;</span>` +
    `${key ? `<span class="jtree-key">${escHtml(key)}</span><span class="jtree-colon">: </span>` : ''}` +
    `<span class="jtree-bracket">${bracket[0]}</span>` +
    `<span class="jtree-count">${entries.length} ${isArray ? 'items' : 'keys'}</span>` +
    `<span class="jtree-bracket">${bracket[1]}</span>`;

  const children = document.createElement('div');
  children.className = 'jtree-children';

  for (const [k, v] of entries) {
    children.appendChild(buildTreeNode(v, isArray ? k : k, mdPane));
  }

  header.addEventListener('click', (e) => {
    e.stopPropagation();
    const expanded = wrap.classList.toggle('expanded');
    header.querySelector('.jtree-toggle').innerHTML = expanded ? '&#9660;' : '&#9654;';
  });

  // Auto-expand top level
  if (!key) {
    wrap.classList.add('expanded');
    header.querySelector('.jtree-toggle').innerHTML = '&#9660;';
  }

  wrap.appendChild(header);
  wrap.appendChild(children);
  return wrap;
}

function formatLeaf(key, valueHtml) {
  return `<div class="jtree-leaf">${key ? `<span class="jtree-key">${escHtml(key)}</span><span class="jtree-colon">: </span>` : ''}${valueHtml}</div>`;
}

function showMarkdownPreview(mdPane, text) {
  mdPane.innerHTML = `<div class="lod-md-content chat-bubble agent">${renderMarkdown(text)}</div>`;
}

function truncate(str, max) {
  if (str.length <= max) return str;
  return str.substring(0, max) + '...';
}

// === Polling ===

export function startEventPolling() {
  if (paused) return;
  fetchEvents();
  pollTimer = setInterval(fetchEvents, 2000);
}

export function stopEventPolling() {
  clearInterval(pollTimer);
  pollTimer = null;
}

// === Helpers ===

function fmtTime(iso) {
  const d = new Date(iso);
  return d.toLocaleTimeString('en-GB', { hour12: false }) + '.' + String(d.getMilliseconds()).padStart(3, '0');
}
