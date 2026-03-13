/**
 * Tab 7: Bus Chat — unified timeline of ALL bus events with chat input.
 * Human/agent messages render as chat bubbles; everything else renders as compact event cards.
 * Cards expand inline to show LOD 1 data on click.
 * Loads 20 newest events initially, lazy-loads older on scroll-up.
 */

import { api, toast } from './api.js';
import { openLodModal, LLM_ICON_SVG } from './eventStream.js';

const PAGE_SIZE = 100;

let pollTimer = null;
let lastTimestamp = null;    // newest seen — for polling new events
let oldestTimestamp = null;   // oldest rendered — for loading older events
let sending = false;
let userScrolled = false;
let loadingOlder = false;
let noMoreOlder = false;

// Dedup: after sending inline, skip re-rendering the same events from the poll
let justSentMessage = null;
let skipNextAgentResponse = false;

// Sources hidden by default (high-volume)
const hiddenSources = new Set(['sensor', 'heartbeat']);
const renderedIds = new Set();

// All known sources for filter buttons
const ALL_SOURCES = [
  'sensor', 'human', 'prime_agent', 'watcher',
  'memory_curator', 'heartbeat', 'scheduler', 'llm_gateway',
];

// n8n webhook URLs per agent — populated dynamically from /config/agents
let webhookHost = 'localhost';
let AGENT_WEBHOOKS = {};
let selectedAgent = 'domo';
let webhookUrl = '';

// Agent display config — populated dynamically from /config/agents
let AGENT_CONFIG = {};
const DEFAULT_AGENT_CONF = { avatar: '?', label: 'Agent', color: 'linear-gradient(135deg, #666, #444)' };

// Currently expanded card id (only one at a time)
let expandedId = null;

const DOM_CAP = 500;

export function initBusChat() {
  const panel = document.getElementById('tab-buschat');
  panel.innerHTML = `
    <div class="buschat-layout">
      <div class="buschat-filters" id="buschat-filters"></div>
      <div id="buschat-timeline" class="buschat-timeline">
        <div id="buschat-load-sentinel" class="lazy-load-sentinel hidden">
          <span class="dim" style="font-size:11px">Loading older events...</span>
        </div>
      </div>
      <div class="chat-input-bar">
        <div class="chat-thinking hidden" id="buschat-thinking">
          <div class="thinking-dots">
            <span class="thinking-dot"></span>
            <span class="thinking-dot"></span>
            <span class="thinking-dot"></span>
          </div>
          <span class="dim" style="font-size:12px" id="buschat-thinking-text">Majordomo is thinking...</span>
        </div>
        <div class="chat-input-row">
          <select id="buschat-agent-select" class="buschat-agent-select" title="Select agent">
            <option value="domo" selected>Domo</option>
          </select>
          <textarea id="buschat-input" placeholder="Send a message to Domo..." autocomplete="off" rows="1"></textarea>
          <button id="buschat-send" class="btn btn-primary">Send</button>
        </div>
        <div class="chat-webhook-row">
          <span class="dim" style="font-size:10px">Webhook:</span>
          <input type="text" id="buschat-webhook-url" class="chat-webhook-input" value="${webhookUrl}">
        </div>
      </div>
    </div>
  `;

  // Build filter buttons
  buildFilters();

  // Wire chat input
  document.getElementById('buschat-send').addEventListener('click', sendMessage);
  const input = document.getElementById('buschat-input');
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  });
  input.addEventListener('input', () => {
    input.style.height = 'auto';
    input.style.height = Math.min(input.scrollHeight, 150) + 'px';
  });

  // Webhook URL config
  document.getElementById('buschat-webhook-url').addEventListener('change', (e) => {
    webhookUrl = e.target.value.trim();
  });

  // Agent selector — populate from registry and wire change handler
  loadAgentSelector();
  document.getElementById('buschat-agent-select').addEventListener('change', (e) => {
    selectedAgent = e.target.value;
    const agentConf = AGENT_CONFIG[selectedAgent] || DEFAULT_AGENT_CONF;
    const webhookRow = document.querySelector('.chat-webhook-row');
    if (selectedAgent === 'all') {
      webhookRow.style.display = 'none';
      document.getElementById('buschat-input').placeholder = 'Send to all agents...';
    } else {
      webhookRow.style.display = '';
      webhookUrl = AGENT_WEBHOOKS[selectedAgent] || '';
      document.getElementById('buschat-webhook-url').value = webhookUrl;
      document.getElementById('buschat-input').placeholder = `Send a message to ${agentConf.label}...`;
    }
  });

  // Scroll tracking: auto-scroll lock + lazy-load older on scroll-up
  const timeline = document.getElementById('buschat-timeline');
  timeline.addEventListener('scroll', () => {
    const atBottom = timeline.scrollHeight - timeline.scrollTop - timeline.clientHeight < 60;
    userScrolled = !atBottom;

    // Lazy-load older when near top
    if (!loadingOlder && !noMoreOlder && timeline.scrollTop < 200) {
      loadOlderTimeline();
    }
  });
}

async function loadAgentSelector() {
  try {
    // Load dashboard config for webhook host alias
    try {
      const dashCfg = await api.get('/config/dashboard');
      if (dashCfg && dashCfg.webhook_host) {
        webhookHost = dashCfg.webhook_host;
      }
    } catch { /* use default localhost */ }

    const agents = await api.get('/config/agents');
    if (!agents || !agents.length) return;
    const select = document.getElementById('buschat-agent-select');
    select.innerHTML = '';

    // Build AGENT_CONFIG and AGENT_WEBHOOKS dynamically from registry
    AGENT_CONFIG = {};
    AGENT_WEBHOOKS = {};
    for (const agent of agents) {
      if (!agent.enabled) continue;
      const cfg = (typeof agent.config === 'string' ? JSON.parse(agent.config || '{}') : agent.config) || {};
      AGENT_CONFIG[agent.agent_id] = {
        avatar: cfg.avatar || agent.display_name?.charAt(0) || agent.agent_id.charAt(0).toUpperCase(),
        label: agent.display_name || agent.agent_id,
        color: cfg.color || 'linear-gradient(135deg, #666, #444)',
      };
      if (agent.wake_url) {
        AGENT_WEBHOOKS[agent.agent_id] = agent.wake_url.replace(/\/\/[^:/]+:(\d+)/, `//${webhookHost}:$1`);
      }

      const opt = document.createElement('option');
      opt.value = agent.agent_id;
      opt.textContent = agent.display_name || agent.agent_id;
      if (agent.agent_id === selectedAgent) opt.selected = true;
      select.appendChild(opt);
    }

    // Add "All" option if there are 2+ agents
    if (select.options.length >= 2) {
      const allOpt = document.createElement('option');
      allOpt.value = 'all';
      allOpt.textContent = 'All';
      if (selectedAgent === 'all') allOpt.selected = true;
      select.appendChild(allOpt);
      AGENT_CONFIG['all'] = { avatar: '\u21C4', label: 'All', color: 'linear-gradient(135deg, #5b8def, #3a5fa0)' };
    }

    // Sync JS state to actual select value (handles disabled agents)
    if (select.value !== selectedAgent) {
      selectedAgent = select.value;
      webhookUrl = AGENT_WEBHOOKS[selectedAgent] || '';
      const agentConf = AGENT_CONFIG[selectedAgent] || DEFAULT_AGENT_CONF;
      const urlEl = document.getElementById('buschat-webhook-url');
      if (urlEl) urlEl.value = webhookUrl;
      const inputEl = document.getElementById('buschat-input');
      if (inputEl) inputEl.placeholder = `Send a message to ${agentConf.label}...`;
    } else {
      webhookUrl = AGENT_WEBHOOKS[selectedAgent] || '';
      const urlEl = document.getElementById('buschat-webhook-url');
      if (urlEl) urlEl.value = webhookUrl;
    }
  } catch { /* ignore — dropdown keeps default options */ }
}

function buildFilters() {
  const bar = document.getElementById('buschat-filters');
  let html = '';
  for (const src of ALL_SOURCES) {
    const active = !hiddenSources.has(src);
    html += `<button class="buschat-filter-btn source-badge ${src}${active ? ' active' : ''}" data-source="${src}">${src}</button>`;
  }
  html += `<div style="flex:1"></div>`;
  html += `<button class="btn btn-sm" id="buschat-latest">Latest</button>`;
  bar.innerHTML = html;

  // Filter toggle handlers
  bar.querySelectorAll('.buschat-filter-btn').forEach(btn => {
    btn.addEventListener('click', () => {
      const src = btn.dataset.source;
      if (hiddenSources.has(src)) {
        hiddenSources.delete(src);
        btn.classList.add('active');
      } else {
        hiddenSources.add(src);
        btn.classList.remove('active');
      }
      // Clear and re-fetch
      resetTimeline();
      fetchTimeline();
    });
  });

  // Latest button
  document.getElementById('buschat-latest').addEventListener('click', () => {
    userScrolled = false;
    scrollToBottom();
  });
}

function resetTimeline() {
  const timeline = document.getElementById('buschat-timeline');
  // Keep the sentinel, remove everything else
  const sentinel = document.getElementById('buschat-load-sentinel');
  timeline.innerHTML = '';
  timeline.appendChild(sentinel);
  sentinel.classList.add('hidden');
  sentinel.innerHTML = '<span class="dim" style="font-size:11px">Loading older events...</span>';
  renderedIds.clear();
  lastTimestamp = null;
  oldestTimestamp = null;
  expandedId = null;
  noMoreOlder = false;
}

// === Rendering ===

function renderHumanBubble(ev) {
  const text = extractText(ev.data);
  const meta = `${fmtTime(ev.timestamp)} &middot; ${ev.id.substring(0, 8)}`;
  const div = document.createElement('div');
  div.className = 'chat-pair chat-live';
  div.dataset.eventId = ev.id;
  div.innerHTML = `
    <div class="chat-bubble-row human">
      <div>
        <div class="chat-bubble human">
          <div class="chat-content">${renderMarkdown(text)}</div>
        </div>
        <div class="chat-meta">${meta}</div>
      </div>
      <div class="chat-avatar human">B</div>
    </div>
  `;
  // Fetch full text from LOD 1 (LOD 0 is truncated to 100 chars)
  fetchFullText(ev.id, div);
  return div;
}

function renderAgentBubble(ev) {
  const text = extractText(ev.data);
  const agentId = ev.agent_id || 'domo';
  const conf = AGENT_CONFIG[agentId] || DEFAULT_AGENT_CONF;
  const promptBtn = `<button class="prompt-view-btn" data-event-id="${ev.id}" data-agent-label="${escHtml(conf.label)}" title="View prompt sent to LLM">&#128203;</button>`;
  const meta = `${fmtTime(ev.timestamp)} &middot; ${conf.label} &middot; ${ev.id.substring(0, 8)} ${promptBtn}`;
  const div = document.createElement('div');
  div.className = 'chat-pair chat-live';
  div.dataset.eventId = ev.id;
  div.innerHTML = `
    <div class="chat-bubble-row agent">
      <div class="chat-avatar agent" style="background:${conf.color}">${conf.avatar}</div>
      <div>
        <div class="chat-bubble agent">
          <div class="chat-content">${renderMarkdown(text)}</div>
        </div>
        <div class="chat-meta">${meta}</div>
      </div>
    </div>
  `;
  // Prompt view button click
  const pBtn = div.querySelector('.prompt-view-btn');
  if (pBtn) pBtn.addEventListener('click', (e) => {
    e.stopPropagation();
    openPromptOverlay(pBtn.dataset.eventId, pBtn.dataset.agentLabel);
  });
  // Fetch full text from LOD 1 (LOD 0 is truncated)
  fetchFullText(ev.id, div);
  return div;
}

/** Async-fetch LOD 1 and update a chat bubble with full text + token metadata. */
async function fetchFullText(eventId, bubbleDiv) {
  try {
    const detail = await api.get(`/bus/event/${eventId}?lod=1`);
    const data = detail.data;

    const fullText = (typeof data === 'object' && data?.text) ? data.text : null;
    if (fullText) {
      const content = bubbleDiv.querySelector('.chat-content');
      if (content) content.innerHTML = renderMarkdown(fullText);
    }

    // Token count display
    if (typeof data === 'object' && data) {
      const pt = data.prompt_tokens ?? data.input_tokens;
      const ct = data.completion_tokens ?? data.output_tokens;
      if (pt != null || ct != null) {
        const meta = bubbleDiv.querySelector('.chat-meta');
        if (meta) {
          let tokenStr = '';
          if (pt != null && ct != null) {
            tokenStr = `${formatTokenCount(pt)} → ${formatTokenCount(ct)} tokens`;
          } else if (pt != null) {
            tokenStr = `${formatTokenCount(pt)} tokens in`;
          } else {
            tokenStr = `${formatTokenCount(ct)} tokens out`;
          }
          // Insert token info before the event ID (last segment)
          // Use textContent — innerHTML decodes &middot; to the actual · char
          meta.textContent = meta.textContent.replace(
            / \xB7 ([a-f0-9]{8})$/,
            ` \xB7 ${tokenStr} \xB7 $1`
          );
        }
      }
    }
  } catch { /* ignore — LOD 0 text stays visible */ }
}

function renderEventCard(ev) {
  const summary = extractText(ev.data);
  const thumbHtml = ev.snapshot_url
    ? `<img class="buschat-thumb" src="${escHtml(ev.snapshot_url)}" alt="" loading="lazy" onerror="this.style.display='none'">`
    : '';
  const isLlm = ev.type === 'llm_call' || ev.source === 'llm_gateway';
  const llmBtnHtml = isLlm
    ? `<button class="llm-audit-btn" title="View full LLM context (prompt, system, response)">${LLM_ICON_SVG}</button>`
    : '';
  const div = document.createElement('div');
  div.className = 'buschat-event-card';
  div.dataset.eventId = ev.id;
  div.innerHTML = `
    <div class="buschat-card-row" data-id="${escHtml(ev.id)}">
      <span class="priority-dot ${ev.priority || 'routine'}"></span>
      <span class="ts">${fmtTime(ev.timestamp)}</span>
      <span class="source-badge ${ev.source}">${ev.source}</span>
      <span class="type-badge">${ev.type}</span>
      ${llmBtnHtml}
      ${thumbHtml}
      <span class="buschat-summary">${escHtml(summary)}</span>
      <span class="buschat-expand-arrow">&#9654;</span>
    </div>
    <div class="buschat-card-detail hidden" data-detail-id="${escHtml(ev.id)}"></div>
  `;

  // Click to expand/collapse
  const row = div.querySelector('.buschat-card-row');
  row.addEventListener('click', () => toggleExpand(ev.id, div));

  // LLM audit button opens modal at LOD 2
  const llmBtn = div.querySelector('.llm-audit-btn');
  if (llmBtn) {
    llmBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      openLodModal(ev.id, 2);
    });
  }

  return div;
}

async function toggleExpand(eventId, cardDiv) {
  const detailDiv = cardDiv.querySelector('.buschat-card-detail');
  const arrow = cardDiv.querySelector('.buschat-expand-arrow');

  if (expandedId === eventId) {
    // Collapse
    detailDiv.classList.add('hidden');
    detailDiv.innerHTML = '';
    arrow.classList.remove('expanded');
    expandedId = null;
    return;
  }

  // Collapse previous
  if (expandedId) {
    const prev = document.querySelector(`.buschat-card-detail[data-detail-id="${CSS.escape(expandedId)}"]`);
    if (prev) {
      prev.classList.add('hidden');
      prev.innerHTML = '';
      const prevArrow = prev.parentElement.querySelector('.buschat-expand-arrow');
      if (prevArrow) prevArrow.classList.remove('expanded');
    }
  }

  // Expand this one
  expandedId = eventId;
  arrow.classList.add('expanded');
  detailDiv.classList.remove('hidden');
  detailDiv.innerHTML = '<span class="dim" style="font-size:11px;padding:8px">Loading...</span>';

  try {
    const detail = await api.get(`/bus/event/${eventId}?lod=1`);
    const lod1 = detail.lod_1 ?? detail.data ?? detail;
    const snapHtml = detail.snapshot_url
      ? `<div class="buschat-detail-snap"><img src="${escHtml(detail.snapshot_url)}" alt="Snapshot" loading="lazy" onerror="this.parentElement.innerHTML='<span class=\\'dim\\' style=\\'font-size:11px\\'>Snapshot expired</span>'"></div>`
      : '';
    detailDiv.innerHTML = snapHtml + `<pre class="buschat-detail-pre">${escHtml(JSON.stringify(lod1, null, 2))}</pre>`;
  } catch (err) {
    detailDiv.innerHTML = `<span class="dim" style="font-size:11px;padding:8px;color:var(--red)">Error: ${escHtml(err.message)}</span>`;
  }
}

// === Data Fetching ===

// Process an event: apply filters, dedup, render, return element or null
function processEvent(ev) {
  if (renderedIds.has(ev.id)) return null;

  // Dedup: skip events already rendered inline after a send
  if (justSentMessage && ev.source === 'human' && ev.type === 'message') {
    const evText = extractText(ev.data);
    if (evText.startsWith(justSentMessage.substring(0, 50))) {
      renderedIds.add(ev.id);
      justSentMessage = null;
      skipNextAgentResponse = true;
      return null;
    }
  }
  if (skipNextAgentResponse && ev.source === 'prime_agent' && ev.type === 'response') {
    renderedIds.add(ev.id);
    skipNextAgentResponse = false;
    return null;
  }

  if (hiddenSources.has(ev.source)) {
    renderedIds.add(ev.id);
    return null;
  }
  renderedIds.add(ev.id);

  if (ev.source === 'human' && ev.type === 'message') {
    return renderHumanBubble(ev);
  } else if (ev.source === 'prime_agent' && ev.type === 'response') {
    return renderAgentBubble(ev);
  } else {
    return renderEventCard(ev);
  }
}

// Fetch newest events (initial load + polling)
async function fetchTimeline() {
  try {
    const params = new URLSearchParams();
    params.set('lod', '0');

    if (lastTimestamp) {
      // Polling: get new events since last seen, ascending
      params.set('since', lastTimestamp);
      params.set('order', 'asc');
      params.set('limit', '50');
    } else {
      // Initial load: get newest PAGE_SIZE, desc
      params.set('order', 'desc');
      params.set('limit', String(PAGE_SIZE));
    }

    let events = await api.get(`/bus/log?${params}`);
    if (!events || !events.length) return;

    const isInitial = !lastTimestamp;

    // For initial load, reverse desc results so oldest renders first
    if (isInitial) {
      events = events.reverse();
    }

    // Track timestamps from raw events (before filtering) so lazy-load works
    // even when all visible events are filtered out
    for (const ev of events) {
      if (!oldestTimestamp || new Date(ev.timestamp) < new Date(oldestTimestamp)) {
        oldestTimestamp = ev.timestamp;
      }
    }

    const timeline = document.getElementById('buschat-timeline');
    let appended = 0;

    for (const ev of events) {
      const el = processEvent(ev);
      if (el) {
        timeline.appendChild(el);
        appended++;
      }
    }

    // Update newest timestamp for polling
    // For initial (reversed), newest is last; for incremental (asc), newest is last
    const newest = events[events.length - 1];
    if (newest) lastTimestamp = newest.timestamp;

    // Cap DOM (remove from top, keep sentinel)
    const sentinel = document.getElementById('buschat-load-sentinel');
    while (timeline.children.length > DOM_CAP + 1) { // +1 for sentinel
      const child = timeline.children[0];
      if (child === sentinel) break;  // don't remove sentinel
      const removedId = child.dataset?.eventId;
      if (removedId) renderedIds.delete(removedId);
      child.remove();
    }

    // Auto-scroll if user hasn't scrolled away
    if (appended > 0 && !userScrolled) {
      scrollToBottom();
    }

    // After initial load, if all events were filtered (e.g. all sensor),
    // keep loading older batches until we find visible content
    if (isInitial && appended === 0 && !noMoreOlder) {
      for (let attempt = 0; attempt < 20 && !noMoreOlder; attempt++) {
        const before = timeline.children.length;
        await loadOlderTimeline();
        if (timeline.children.length > before + 1) break;  // +1 for sentinel
      }
      if (!userScrolled) scrollToBottom();
    }
  } catch (err) {
    // Silently ignore poll errors (bus may be restarting)
  }
}

// Lazy-load older events when scrolling up
async function loadOlderTimeline() {
  if (loadingOlder || noMoreOlder || !oldestTimestamp) return;
  loadingOlder = true;
  const sentinel = document.getElementById('buschat-load-sentinel');
  sentinel.classList.remove('hidden');

  try {
    const params = new URLSearchParams();
    params.set('lod', '0');
    params.set('until', oldestTimestamp);
    params.set('order', 'desc');
    params.set('limit', String(PAGE_SIZE));

    const events = await api.get(`/bus/log?${params}`);

    if (!events.length || events.length <= 1) {
      noMoreOlder = true;
      sentinel.innerHTML = '<span class="dim" style="font-size:11px">Beginning of event log</span>';
      return;
    }

    // Reverse to chronological (oldest first) for prepending
    events.reverse();

    // Track oldest timestamp from raw events (before filtering)
    for (const ev of events) {
      if (!oldestTimestamp || new Date(ev.timestamp) < new Date(oldestTimestamp)) {
        oldestTimestamp = ev.timestamp;
      }
    }

    const timeline = document.getElementById('buschat-timeline');

    // Save scroll position to restore after prepending
    const scrollBefore = timeline.scrollHeight;

    // Collect rendered elements first, then batch-insert in order
    const elements = [];
    for (const ev of events) {
      const el = processEvent(ev);
      if (el) elements.push(el);
    }
    const added = elements.length;

    // Insert in chronological order after the sentinel
    let insertAfter = sentinel;
    for (const el of elements) {
      insertAfter.after(el);
      insertAfter = el;
    }

    // Restore scroll so content doesn't jump
    const scrollAfter = timeline.scrollHeight;
    timeline.scrollTop += (scrollAfter - scrollBefore);

    if (added === 0) {
      noMoreOlder = true;
      sentinel.innerHTML = '<span class="dim" style="font-size:11px">Beginning of event log</span>';
    } else {
      sentinel.classList.add('hidden');
    }
  } catch (err) {
    sentinel.innerHTML = '<span class="dim" style="font-size:11px;color:var(--red)">Error loading</span>';
  } finally {
    loadingOlder = false;
  }
}

// === Chat Send ===

async function sendMessage() {
  if (sending) return;

  const input = document.getElementById('buschat-input');
  const text = input.value.trim();
  if (!text) return;

  sending = true;
  input.disabled = true;
  document.getElementById('buschat-send').disabled = true;

  // Show user bubble immediately
  const timeline = document.getElementById('buschat-timeline');
  const liveDiv = document.createElement('div');
  liveDiv.className = 'chat-pair chat-live';
  liveDiv.innerHTML = `
    <div class="chat-bubble-row human">
      <div>
        <div class="chat-bubble human">
          <div class="chat-content">${renderMarkdown(text)}</div>
        </div>
        <div class="chat-meta">now</div>
      </div>
      <div class="chat-avatar human">B</div>
    </div>
  `;
  timeline.appendChild(liveDiv);
  userScrolled = false;
  scrollToBottom();

  // Show thinking with agent name
  const thinkingEl = document.getElementById('buschat-thinking');
  const thinkConf = AGENT_CONFIG[selectedAgent] || DEFAULT_AGENT_CONF;
  document.getElementById('buschat-thinking-text').textContent = `${thinkConf.label} is thinking...`;
  thinkingEl.classList.remove('hidden');
  input.value = '';
  input.style.height = 'auto';

  const sendAgent = selectedAgent;  // capture at send time

  if (sendAgent === 'all') {
    // Parallel send to all enabled agents with webhooks
    const agents = Object.keys(AGENT_WEBHOOKS);
    document.getElementById('buschat-thinking-text').textContent = 'All agents are thinking...';

    const results = await Promise.allSettled(
      agents.map(agentId =>
        fetch(AGENT_WEBHOOKS[agentId], {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            type: 'chat_message',
            message: text,
            source: 'dashboard',
            agent_id: agentId,
          }),
        }).then(async resp => {
          if (!resp.ok) {
            const errText = await resp.text().catch(() => 'unknown error');
            throw new Error(`Webhook ${resp.status}: ${errText}`);
          }
          const raw = await resp.text();
          if (!raw || !raw.trim()) {
            throw new Error('Empty response — is the n8n workflow active?');
          }
          let data;
          try { data = JSON.parse(raw); } catch { data = { response: raw }; }
          return { agentId, text: extractAgentResponse(data), data };
        })
      )
    );

    let anySuccess = false;
    for (let i = 0; i < results.length; i++) {
      const result = results[i];
      const agentId = agents[i];
      const conf = AGENT_CONFIG[agentId] || DEFAULT_AGENT_CONF;
      if (result.status === 'fulfilled') {
        let bothTokenMeta = '';
        const rd = result.value.data;
        if (typeof rd === 'object' && rd) {
          const pt = rd.prompt_tokens ?? rd.input_tokens;
          const ct = rd.completion_tokens ?? rd.output_tokens;
          if (pt != null && ct != null) {
            bothTokenMeta = ` &middot; ${formatTokenCount(pt)} → ${formatTokenCount(ct)} tokens`;
          } else if (pt != null) {
            bothTokenMeta = ` &middot; ${formatTokenCount(pt)} tokens in`;
          } else if (ct != null) {
            bothTokenMeta = ` &middot; ${formatTokenCount(ct)} tokens out`;
          }
        }
        liveDiv.innerHTML += `
          <div class="chat-bubble-row agent">
            <div class="chat-avatar agent" style="background:${conf.color}">${conf.avatar}</div>
            <div>
              <div class="chat-bubble agent">
                <div class="chat-content">${renderMarkdown(result.value.text)}</div>
              </div>
              <div class="chat-meta">${conf.label}${bothTokenMeta} &middot; just now</div>
            </div>
          </div>
        `;
        anySuccess = true;
      } else {
        liveDiv.innerHTML += `
          <div class="chat-bubble-row agent">
            <div class="chat-avatar agent" style="background:linear-gradient(135deg,var(--red),#c0392b)">!</div>
            <div>
              <div class="chat-bubble agent" style="border-color:var(--red);background:var(--red-dim)">
                <div class="chat-content">${escHtml(conf.label)}: ${escHtml(result.reason.message)}</div>
              </div>
              <div class="chat-meta">Check that the n8n workflow is active and the webhook URL is correct</div>
            </div>
          </div>
        `;
      }
    }
    scrollToBottom();
    toast(anySuccess ? 'Agents responded' : 'All agents failed', anySuccess ? 'success' : 'error');
    justSentMessage = text;

    sending = false;
    input.disabled = false;
    document.getElementById('buschat-send').disabled = false;
    document.getElementById('buschat-thinking').classList.add('hidden');
    input.focus();
    return;
  }

  const sendConf = AGENT_CONFIG[sendAgent] || DEFAULT_AGENT_CONF;

  try {
    const resp = await fetch(webhookUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        type: 'chat_message',
        message: text,
        source: 'dashboard',
        agent_id: sendAgent,
      }),
    });

    if (!resp.ok) {
      const errText = await resp.text().catch(() => 'unknown error');
      throw new Error(`Webhook ${resp.status}: ${errText}`);
    }

    const raw = await resp.text();
    if (!raw || !raw.trim()) {
      throw new Error('Webhook returned empty response — is the n8n workflow active and connected?');
    }

    let data;
    try { data = JSON.parse(raw); } catch { data = { response: raw }; }
    const agentText = extractAgentResponse(data);

    let tokenMeta = '';
    if (typeof data === 'object' && data) {
      const pt = data.prompt_tokens ?? data.input_tokens;
      const ct = data.completion_tokens ?? data.output_tokens;
      if (pt != null && ct != null) {
        tokenMeta = ` &middot; ${formatTokenCount(pt)} → ${formatTokenCount(ct)} tokens`;
      } else if (pt != null) {
        tokenMeta = ` &middot; ${formatTokenCount(pt)} tokens in`;
      } else if (ct != null) {
        tokenMeta = ` &middot; ${formatTokenCount(ct)} tokens out`;
      }
    }

    liveDiv.innerHTML += `
      <div class="chat-bubble-row agent">
        <div class="chat-avatar agent" style="background:${sendConf.color}">${sendConf.avatar}</div>
        <div>
          <div class="chat-bubble agent">
            <div class="chat-content">${renderMarkdown(agentText)}</div>
          </div>
          <div class="chat-meta">${sendConf.label}${tokenMeta} &middot; just now</div>
        </div>
      </div>
    `;
    scrollToBottom();
    toast('Agent responded', 'success');

    // Mark dedup so fetchTimeline skips these events
    justSentMessage = text;

  } catch (err) {
    liveDiv.innerHTML += `
      <div class="chat-bubble-row agent">
        <div class="chat-avatar agent" style="background:linear-gradient(135deg,var(--red),#c0392b)">!</div>
        <div>
          <div class="chat-bubble agent" style="border-color:var(--red);background:var(--red-dim)">
            <div class="chat-content">Error: ${escHtml(err.message)}</div>
          </div>
          <div class="chat-meta">Check that the n8n workflow is active and the webhook URL is correct</div>
        </div>
      </div>
    `;
    scrollToBottom();
    toast(`Chat error: ${err.message}`, 'error');
  } finally {
    sending = false;
    input.disabled = false;
    document.getElementById('buschat-send').disabled = false;
    document.getElementById('buschat-thinking').classList.add('hidden');
    input.focus();
  }
}

function extractAgentResponse(data) {
  if (typeof data === 'string') return data;
  if (Array.isArray(data) && data.length > 0) return extractAgentResponse(data[0]);
  if (data.output) return data.output;
  if (data.response) return data.response;
  if (data.text) return data.text;
  if (data.message) return data.message;
  return JSON.stringify(data, null, 2);
}

// === Polling ===

export function startBusChatPolling() {
  fetchTimeline();
  pollTimer = setInterval(fetchTimeline, 2500);
}

export function stopBusChatPolling() {
  clearInterval(pollTimer);
  pollTimer = null;
}

// === Utilities (component-local, same as chatView) ===

function scrollToBottom() {
  const timeline = document.getElementById('buschat-timeline');
  timeline.scrollTop = timeline.scrollHeight;
}

function fmtTime(iso) {
  const d = new Date(iso);
  return d.toLocaleTimeString('en-GB', { hour12: false });
}

function formatTokenCount(n) {
  if (n >= 1000) return (n / 1000).toFixed(1) + 'K';
  return String(n);
}

function extractText(data) {
  if (data == null) return '';
  if (typeof data === 'string') return data;
  if (typeof data === 'object' && data.text) return data.text;
  return JSON.stringify(data);
}

function escHtml(str) {
  const div = document.createElement('div');
  div.textContent = str;
  return div.innerHTML;
}

async function openPromptOverlay(eventId, agentLabel) {
  const overlay = document.getElementById('prompt-overlay');
  const title = document.getElementById('prompt-overlay-title');
  const body = document.getElementById('prompt-overlay-body');
  title.textContent = `Prompt sent to ${agentLabel || 'Agent'}`;
  body.innerHTML = '<span class="dim" style="font-size:12px">Loading...</span>';
  overlay.classList.remove('hidden');

  try {
    const detail = await api.get(`/bus/event/${eventId}?lod=3`);
    const d = detail.data || detail.lod_3 || detail;
    if (d && (d.system_prompt || d.chat_input)) {
      let html = '';
      if (d.system_prompt) {
        html += `<div class="prompt-section"><h3>System Prompt</h3><div class="prompt-rendered">${renderMarkdown(d.system_prompt)}</div></div>`;
      }
      if (d.chat_history && d.chat_history.length > 0) {
        let chatHtml = '<div class="prompt-chat-history">';
        for (const turn of d.chat_history) {
          if (turn.human) chatHtml += `<div class="prompt-chat-turn human"><span class="prompt-chat-role">Human:</span> ${escHtml(turn.human)}</div>`;
          if (turn.agent) chatHtml += `<div class="prompt-chat-turn agent"><span class="prompt-chat-role">Agent:</span> ${escHtml(turn.agent)}</div>`;
        }
        chatHtml += '</div>';
        html += `<div class="prompt-section"><h3>Chat History (${d.chat_history.length} turns)</h3><div class="prompt-rendered">${chatHtml}</div></div>`;
      }
      if (d.chat_input) {
        html += `<div class="prompt-section"><h3>User Message</h3><div class="prompt-rendered">${renderMarkdown(d.chat_input)}</div></div>`;
      }
      const note = d.note || 'Tool schemas injected by LangChain are not captured here.';
      html += `<div class="prompt-note">${escHtml(note)}</div>`;
      body.innerHTML = html;
    } else {
      body.innerHTML = '<span class="dim" style="font-size:12px">No prompt data available for this event. Prompt capture requires events published after this feature was enabled.</span>';
    }
  } catch (err) {
    body.innerHTML = `<span class="dim" style="font-size:12px;color:var(--red)">Error loading prompt: ${escHtml(err.message)}</span>`;
  }
}

function renderMarkdown(text) {
  if (!text) return '';
  let html = escHtml(text);

  html = html.replace(/```(\w*)\n([\s\S]*?)```/g, (_, lang, code) =>
    `<pre><code>${code.trim()}</code></pre>`
  );
  html = html.replace(/```([\s\S]*?)```/g, (_, code) =>
    `<pre><code>${code.trim()}</code></pre>`
  );
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>');
  html = html.replace(/\*\*\*(.+?)\*\*\*/g, '<strong><em>$1</em></strong>');
  html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  html = html.replace(/(?<!\*)\*([^*]+?)\*(?!\*)/g, '<em>$1</em>');
  html = html.replace(/^#{6}\s+(.+)$/gm, '<h6>$1</h6>');
  html = html.replace(/^#{5}\s+(.+)$/gm, '<h5>$1</h5>');
  html = html.replace(/^#{4}\s+(.+)$/gm, '<h4>$1</h4>');
  html = html.replace(/^###\s+(.+)$/gm, '<h3>$1</h3>');
  html = html.replace(/^##\s+(.+)$/gm, '<h2>$1</h2>');
  html = html.replace(/^#\s+(.+)$/gm, '<h1>$1</h1>');
  html = html.replace(/^&gt;\s+(.+)$/gm, '<blockquote>$1</blockquote>');
  html = html.replace(/^---+$/gm, '<hr>');
  html = html.replace(/^[\-\*]\s+(.+)$/gm, '<li>$1</li>');
  html = html.replace(/((?:<li>.*<\/li>\n?)+)/g, '<ul>$1</ul>');
  html = html.replace(/^\d+\.\s+(.+)$/gm, '<li>$1</li>');
  html = html.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
  html = html.replace(/\n\n+/g, '</p><p>');
  html = html.replace(/(?<!<\/pre>)\n(?!<)/g, '<br>');
  html = '<p>' + html + '</p>';
  html = html.replace(/<p>\s*<\/p>/g, '');
  html = html.replace(/<p>\s*(<(?:pre|h[1-6]|ul|ol|blockquote|hr)[\s>])/g, '$1');
  html = html.replace(/(<\/(?:pre|h[1-6]|ul|ol|blockquote|hr)>)\s*<\/p>/g, '$1');

  return html;
}
