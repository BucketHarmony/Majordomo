/**
 * Tab 5: Causal Chain viewer + temporal context.
 */

import { api, toast } from './api.js';

// Source -> color mapping for SVG nodes
const SOURCE_COLORS = {
  sensor: '#4dd0e1',
  human: '#5b8def',
  prime_agent: '#3dd68c',
  watcher: '#ff9800',
  memory_curator: '#b388ff',
  heartbeat: '#ffc107',
  scheduler: '#ffc107',
  llm_gateway: '#b388ff',
};

export function initChainViewer() {
  const panel = document.getElementById('tab-chains');
  panel.innerHTML = `
    <!-- Chain Tracer -->
    <div class="card">
      <div class="card-header">
        <span class="card-title">Causal Chain Tracer</span>
      </div>
      <div class="toolbar">
        <input type="text" id="chain-input" placeholder="Enter event ID" style="width:320px">
        <button id="chain-trace" class="btn btn-primary">Trace Chain</button>
      </div>
      <div id="chain-result"></div>
    </div>

    <!-- Temporal Context -->
    <div class="card">
      <div class="card-header">
        <span class="card-title">Temporal Context</span>
      </div>
      <div class="toolbar">
        <input type="text" id="ctx-input" placeholder="Enter event ID" style="width:320px">
        <label style="font-size:12px;color:var(--text-dim)">Window (seconds)</label>
        <input type="range" id="ctx-window" min="30" max="1800" value="300" style="width:150px">
        <span id="ctx-window-val" class="dim" style="font-size:12px">300s</span>
        <button id="ctx-fetch" class="btn btn-primary">Get Context</button>
      </div>
      <div id="ctx-result"></div>
    </div>
  `;

  document.getElementById('chain-trace').addEventListener('click', traceChain);
  document.getElementById('chain-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') traceChain();
  });

  document.getElementById('ctx-fetch').addEventListener('click', fetchContext);
  document.getElementById('ctx-input').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') fetchContext();
  });

  document.getElementById('ctx-window').addEventListener('input', (e) => {
    document.getElementById('ctx-window-val').textContent = e.target.value + 's';
  });
}

async function traceChain() {
  const eventId = document.getElementById('chain-input').value.trim();
  if (!eventId) { toast('Enter an event ID', 'error'); return; }

  const container = document.getElementById('chain-result');
  container.innerHTML = '<div class="dim">Loading chain...</div>';

  try {
    const chain = await api.get(`/bus/chain/${eventId}`);
    if (!chain.length) {
      container.innerHTML = '<div class="dim">No chain found for this event</div>';
      return;
    }

    renderChainSVG(container, chain, eventId);
  } catch (err) {
    container.innerHTML = `<div style="color:var(--red)">Error: ${esc(err.message)}</div>`;
  }
}

function renderChainSVG(container, chain, highlightId) {
  const nodeW = 220;
  const nodeH = 60;
  const gapX = 40;
  const padX = 20;
  const padY = 20;
  const totalW = chain.length * (nodeW + gapX) - gapX + padX * 2;
  const totalH = nodeH + padY * 2 + 40;

  let svg = `<svg class="chain-svg" viewBox="0 0 ${totalW} ${totalH}" style="min-height:${totalH}px">`;

  chain.forEach((ev, i) => {
    const x = padX + i * (nodeW + gapX);
    const y = padY;
    const color = SOURCE_COLORS[ev.source] || '#666';
    const isHighlight = ev.id === highlightId;
    const strokeW = isHighlight ? 2.5 : 1.5;

    // Arrow from previous node
    if (i > 0) {
      const prevX = padX + (i - 1) * (nodeW + gapX) + nodeW;
      const arrowY = y + nodeH / 2;
      svg += `<line x1="${prevX}" y1="${arrowY}" x2="${x}" y2="${arrowY}" stroke="#555" stroke-width="1.5" marker-end="url(#arrowhead)"/>`;
    }

    // Node box
    svg += `
      <g class="chain-node" data-id="${ev.id}">
        <rect x="${x}" y="${y}" width="${nodeW}" height="${nodeH}" fill="#1a1d27" stroke="${color}" stroke-width="${strokeW}"/>
        <text x="${x + 10}" y="${y + 18}" fill="${color}" font-size="10" font-weight="600">${ev.source.toUpperCase()}</text>
        <text x="${x + 10}" y="${y + 32}" fill="#e1e4ea" font-size="11">${ev.type}</text>
        <text x="${x + 10}" y="${y + 48}" fill="#8b8fa3" font-size="9" font-family="monospace">${ev.id.substring(0, 12)}... ${fmtTime(ev.timestamp)}</text>
      </g>
    `;
  });

  // Arrow marker definition
  svg += `
    <defs>
      <marker id="arrowhead" markerWidth="8" markerHeight="6" refX="8" refY="3" orient="auto">
        <polygon points="0 0, 8 3, 0 6" fill="#555"/>
      </marker>
    </defs>
  `;

  svg += '</svg>';

  // Also add clickable details below
  let details = '<div class="mt-8">';
  for (const ev of chain) {
    const color = SOURCE_COLORS[ev.source] || '#666';
    details += `
      <div class="stat-row" style="cursor:pointer;padding:6px 8px;border-left:3px solid ${color}" data-chain-id="${ev.id}">
        <span>
          <span class="source-badge ${ev.source}" style="margin-right:6px">${ev.source}</span>
          <span class="type-badge">${ev.type}</span>
          <span class="dim" style="margin-left:8px">${esc(extractText(ev.data))}</span>
        </span>
        <span class="ts">${fmtTime(ev.timestamp)}</span>
      </div>
    `;
  }
  details += '</div>';

  container.innerHTML = svg + details;

  // Click handlers for detail rows
  container.querySelectorAll('[data-chain-id]').forEach(row => {
    row.addEventListener('click', () => {
      const id = row.dataset.chainId;
      // Open the LOD modal (reuse from eventStream)
      openChainEventModal(id);
    });
  });
}

async function openChainEventModal(eventId) {
  const overlay = document.getElementById('modal-overlay');
  overlay.classList.remove('hidden');
  document.getElementById('modal-title').textContent = `Event ${eventId.substring(0, 8)}...`;

  document.querySelectorAll('.modal-tab').forEach((t, i) => t.classList.toggle('active', i === 0));
  document.querySelectorAll('.modal-tab').forEach(tab => {
    tab.onclick = () => {
      document.querySelectorAll('.modal-tab').forEach(t => t.classList.remove('active'));
      tab.classList.add('active');
      loadChainLod(eventId, parseInt(tab.dataset.lod));
    };
  });

  await loadChainLod(eventId, 0);
}

async function loadChainLod(eventId, lod) {
  const body = document.getElementById('modal-body');
  body.innerHTML = '<div class="dim">Loading...</div>';
  try {
    const ev = await api.get(`/bus/event/${eventId}?lod=${lod}`);
    const data = ev.data;
    if (typeof data === 'string') {
      body.innerHTML = `<pre>${esc(data)}</pre>`;
    } else if (data === null || data === undefined) {
      body.innerHTML = '<div class="dim">No data at this LOD level</div>';
    } else {
      body.innerHTML = `<pre>${esc(JSON.stringify(data, null, 2))}</pre>`;
    }
  } catch (err) {
    body.innerHTML = `<div style="color:var(--red)">Error: ${esc(err.message)}</div>`;
  }
}

// === Temporal Context ===

async function fetchContext() {
  const eventId = document.getElementById('ctx-input').value.trim();
  if (!eventId) { toast('Enter an event ID', 'error'); return; }

  const window = parseInt(document.getElementById('ctx-window').value);
  const container = document.getElementById('ctx-result');
  container.innerHTML = '<div class="dim">Loading context...</div>';

  try {
    const events = await api.get(`/bus/context/${eventId}?window=${window}`);
    if (!events.length) {
      container.innerHTML = '<div class="dim">No events in this time window</div>';
      return;
    }

    // Render as timeline
    let html = '<div class="timeline">';
    for (const ev of events) {
      const isTarget = ev.id === eventId;
      const color = SOURCE_COLORS[ev.source] || '#666';
      html += `
        <div class="timeline-item ${isTarget ? 'highlight' : ''}">
          <div class="flex items-center gap-8">
            <span class="ts">${fmtTime(ev.timestamp)}</span>
            <span class="source-badge ${ev.source}">${ev.source}</span>
            <span class="type-badge">${ev.type}</span>
            <span class="priority-dot ${ev.priority}" style="margin-left:4px"></span>
          </div>
          <div class="dim" style="margin-top:2px;font-size:12px">${esc(extractText(ev.data))}</div>
        </div>
      `;
    }
    html += '</div>';
    container.innerHTML = html;
  } catch (err) {
    container.innerHTML = `<div style="color:var(--red)">Error: ${esc(err.message)}</div>`;
  }
}

// Helpers
function extractText(data) {
  if (data == null) return '';
  if (typeof data === 'string') return data;
  if (typeof data === 'object' && data.text) return data.text;
  return JSON.stringify(data);
}

function fmtTime(iso) {
  const d = new Date(iso);
  return d.toLocaleTimeString('en-GB', { hour12: false }) + '.' + String(d.getMilliseconds()).padStart(3, '0');
}

function esc(str) {
  const d = document.createElement('div');
  d.textContent = str;
  return d.innerHTML;
}
