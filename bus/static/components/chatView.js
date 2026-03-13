/**
 * Tab 2: Live Chat — conversation view with message input.
 * Shows bus chat history and allows sending messages to the agent via n8n webhook.
 */

import { api, toast } from './api.js';

let pollTimer = null;
let lastCount = 25;
let sending = false;
let lastChatHash = '';

// n8n webhook URLs per agent — populated dynamically from /config/agents
let webhookHost = 'localhost';
let AGENT_WEBHOOKS = {};
let selectedAgent = 'domo';
let webhookUrl = '';

// Agent display config — populated dynamically from /config/agents
let AGENT_CONFIG = {};
const DEFAULT_AGENT_CONF = { avatar: '?', label: 'Agent', color: 'linear-gradient(135deg, #666, #444)' };

export function initChatView() {
  const panel = document.getElementById('tab-chat');
  panel.innerHTML = `
    <div class="chat-layout">
      <div class="toolbar">
        <label style="font-size:12px;color:var(--text-dim)">Show last</label>
        <select id="chat-count">
          <option value="10">10</option>
          <option value="25" selected>25</option>
          <option value="50">50</option>
        </select>
        <label style="font-size:12px;color:var(--text-dim)">conversations</label>
        <div style="flex:1"></div>
        <button id="chat-refresh" class="btn btn-sm btn-primary">Refresh</button>
      </div>
      <div class="chat-messages" id="chat-container">
        <div class="dim" style="text-align:center;padding:40px">Loading chat history...</div>
      </div>
      <div class="chat-input-bar">
        <div class="chat-thinking hidden" id="chat-thinking">
          <div class="thinking-dots">
            <span class="thinking-dot"></span>
            <span class="thinking-dot"></span>
            <span class="thinking-dot"></span>
          </div>
          <span class="dim" style="font-size:12px" id="chat-thinking-text">Majordomo is thinking...</span>
        </div>
        <div class="chat-input-row">
          <select id="chat-agent-select" class="buschat-agent-select" title="Select agent">
            <option value="domo" selected>Domo</option>
          </select>
          <textarea id="chat-input" placeholder="Send a message to Domo..." autocomplete="off" rows="1"></textarea>
          <button id="chat-send" class="btn btn-primary">Send</button>
        </div>
        <div class="chat-webhook-row">
          <span class="dim" style="font-size:10px">Webhook:</span>
          <input type="text" id="chat-webhook-url" class="chat-webhook-input" value="${webhookUrl}">
        </div>
      </div>
    </div>
  `;

  document.getElementById('chat-count').addEventListener('change', (e) => {
    lastCount = parseInt(e.target.value);
    loadChat();
  });
  document.getElementById('chat-refresh').addEventListener('click', loadChat);

  // Chat send
  document.getElementById('chat-send').addEventListener('click', sendMessage);
  const chatInput = document.getElementById('chat-input');
  chatInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
    // Shift+Enter inserts a newline (default textarea behavior)
  });
  // Auto-resize textarea as content grows
  chatInput.addEventListener('input', () => {
    chatInput.style.height = 'auto';
    chatInput.style.height = Math.min(chatInput.scrollHeight, 150) + 'px';
  });

  // Webhook URL config
  document.getElementById('chat-webhook-url').addEventListener('change', (e) => {
    webhookUrl = e.target.value.trim();
  });

  // Agent selector — populate from registry and wire change handler
  loadAgentSelector();
  document.getElementById('chat-agent-select').addEventListener('change', (e) => {
    selectedAgent = e.target.value;
    const agentConf = AGENT_CONFIG[selectedAgent] || DEFAULT_AGENT_CONF;
    const webhookRow = document.querySelector('.chat-webhook-row');
    if (selectedAgent === 'all') {
      webhookRow.style.display = 'none';
      document.getElementById('chat-input').placeholder = 'Send to all agents...';
    } else {
      webhookRow.style.display = '';
      webhookUrl = AGENT_WEBHOOKS[selectedAgent] || '';
      document.getElementById('chat-webhook-url').value = webhookUrl;
      document.getElementById('chat-input').placeholder = `Send a message to ${agentConf.label}...`;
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
    const select = document.getElementById('chat-agent-select');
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
      const urlEl = document.getElementById('chat-webhook-url');
      if (urlEl) urlEl.value = webhookUrl;
      const inputEl = document.getElementById('chat-input');
      if (inputEl) inputEl.placeholder = `Send a message to ${agentConf.label}...`;
    } else {
      webhookUrl = AGENT_WEBHOOKS[selectedAgent] || '';
      const urlEl = document.getElementById('chat-webhook-url');
      if (urlEl) urlEl.value = webhookUrl;
    }
  } catch { /* ignore — dropdown keeps default options */ }
}

function humanBubble(content, meta) {
  return `
    <div class="chat-bubble-row human">
      <div>
        <div class="chat-bubble human">
          <div class="chat-content">${content}</div>
        </div>
        <div class="chat-meta">${meta}</div>
      </div>
      <div class="chat-avatar human">B</div>
    </div>
  `;
}

function agentBubble(content, meta, agentId, eventId) {
  const conf = AGENT_CONFIG[agentId] || DEFAULT_AGENT_CONF;
  const promptBtn = eventId
    ? ` <button class="prompt-view-btn" data-event-id="${escHtml(eventId)}" data-agent-label="${escHtml(conf.label)}" title="View prompt sent to LLM">&#128203;</button>`
    : '';
  return `
    <div class="chat-bubble-row agent">
      <div class="chat-avatar agent" style="background:${conf.color}">${conf.avatar}</div>
      <div>
        <div class="chat-bubble agent">
          <div class="chat-content">${content}</div>
        </div>
        <div class="chat-meta">${meta}${promptBtn}</div>
      </div>
    </div>
  `;
}

async function sendMessage() {
  if (sending) return;

  const input = document.getElementById('chat-input');
  const text = input.value.trim();
  if (!text) return;

  sending = true;
  input.disabled = true;
  document.getElementById('chat-send').disabled = true;

  // Show user message immediately
  const container = document.getElementById('chat-container');
  const liveDiv = document.createElement('div');
  liveDiv.className = 'chat-pair chat-live';
  liveDiv.innerHTML = humanBubble(renderMarkdown(text), 'now');
  container.appendChild(liveDiv);
  scrollToBottom();

  // Show thinking indicator with agent name
  const thinkConf = AGENT_CONFIG[selectedAgent] || DEFAULT_AGENT_CONF;
  document.getElementById('chat-thinking-text').textContent = `${thinkConf.label} is thinking...`;
  document.getElementById('chat-thinking').classList.remove('hidden');
  input.value = '';
  input.style.height = 'auto';

  const sendAgent = selectedAgent;

  if (sendAgent === 'all') {
    // Parallel send to all enabled agents with webhooks
    const agents = Object.keys(AGENT_WEBHOOKS);
    document.getElementById('chat-thinking-text').textContent = 'All agents are thinking...';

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
        liveDiv.innerHTML += agentBubble(renderMarkdown(result.value.text), `${conf.label}${tokenMeta(result.value.data)} &middot; just now`, agentId, null);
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
    setTimeout(loadChat, 1500);

    sending = false;
    input.disabled = false;
    document.getElementById('chat-send').disabled = false;
    document.getElementById('chat-thinking').classList.add('hidden');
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
    try {
      data = JSON.parse(raw);
    } catch {
      data = { response: raw };
    }
    const agentText = extractAgentResponse(data);

    liveDiv.innerHTML += agentBubble(renderMarkdown(agentText), `${sendConf.label}${tokenMeta(data)} &middot; just now`, sendAgent, null);
    scrollToBottom();
    toast('Agent responded', 'success');

    setTimeout(loadChat, 1500);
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
    document.getElementById('chat-send').disabled = false;
    document.getElementById('chat-thinking').classList.add('hidden');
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

function scrollToBottom() {
  const container = document.getElementById('chat-container');
  container.scrollTop = container.scrollHeight;
}

async function loadChat() {
  const container = document.getElementById('chat-container');
  try {
    const pairs = await api.get(`/bus/chat?last=${lastCount}`);
    if (!pairs.length) {
      lastChatHash = '';
      container.innerHTML = '<div class="dim" style="text-align:center;padding:40px">No conversations yet. Send a message below to get started.</div>';
      return;
    }

    // Skip DOM update if data hasn't changed
    const hash = JSON.stringify(pairs.map(p => [
      p.human_event.id,
      p.response_event ? p.response_event.id : null,
      (p.inline_events || []).length,
    ]));
    if (hash === lastChatHash) return;
    lastChatHash = hash;

    container.innerHTML = '';
    for (const pair of pairs) {
      const div = document.createElement('div');
      div.className = 'chat-pair';

      // Human message
      div.innerHTML += humanBubble(
        renderMarkdown(extractText(pair.human_event.data)),
        `${fmtTime(pair.human_event.timestamp)} &middot; ${pair.human_event.id.substring(0, 8)}`
      );

      // Inline events
      if (pair.inline_events && pair.inline_events.length) {
        for (const inline of pair.inline_events) {
          div.innerHTML += `
            <div class="chat-inline">${inline.type}: ${escHtml(extractText(inline.data))}</div>
          `;
        }
      }

      // Agent response
      if (pair.response_event) {
        const respAgentId = pair.response_event.agent_id || 'domo';
        const respConf = AGENT_CONFIG[respAgentId] || DEFAULT_AGENT_CONF;
        div.innerHTML += agentBubble(
          renderMarkdown(extractText(pair.response_event.data)),
          `${fmtTime(pair.response_event.timestamp)} &middot; ${respConf.label}${tokenMeta(pair.response_event.data)} &middot; ${pair.response_event.id.substring(0, 8)}`,
          respAgentId,
          pair.response_event.id
        );
      } else {
        div.innerHTML += `
          <div class="chat-bubble-row agent">
            <div class="chat-avatar agent" style="opacity:0.4">M</div>
            <div class="chat-bubble agent" style="opacity:0.4;font-style:italic">Awaiting response...</div>
          </div>
        `;
      }

      container.appendChild(div);
    }
    // Wire up prompt view buttons (delegated)
    container.querySelectorAll('.prompt-view-btn').forEach(btn => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        openPromptOverlay(btn.dataset.eventId, btn.dataset.agentLabel);
      });
    });
    scrollToBottom();
  } catch (err) {
    container.innerHTML = `<div class="dim" style="color:var(--red);text-align:center;padding:40px">Error: ${escHtml(err.message)}</div>`;
  }
}

export function startChatPolling() {
  loadChat();
  pollTimer = setInterval(loadChat, 5000);
}

export function stopChatPolling() {
  clearInterval(pollTimer);
  pollTimer = null;
}

function formatTokenCount(n) {
  if (n >= 1000) return (n / 1000).toFixed(1) + 'K';
  return String(n);
}

function tokenMeta(data) {
  if (typeof data !== 'object' || !data) return '';
  const pt = data.prompt_tokens ?? data.input_tokens;
  const ct = data.completion_tokens ?? data.output_tokens;
  if (pt == null && ct == null) return '';
  if (pt != null && ct != null) return ` &middot; ${formatTokenCount(pt)} \u2192 ${formatTokenCount(ct)} tokens`;
  if (pt != null) return ` &middot; ${formatTokenCount(pt)} tokens in`;
  return ` &middot; ${formatTokenCount(ct)} tokens out`;
}

function fmtTime(iso) {
  const d = new Date(iso);
  return d.toLocaleTimeString('en-GB', { hour12: false });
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

/** Lightweight markdown to HTML renderer for chat bubbles. */
function renderMarkdown(text) {
  if (!text) return '';
  let html = escHtml(text);

  // Code blocks (```lang\n...\n```)
  html = html.replace(/```(\w*)\n([\s\S]*?)```/g, (_, lang, code) =>
    `<pre><code>${code.trim()}</code></pre>`
  );
  html = html.replace(/```([\s\S]*?)```/g, (_, code) =>
    `<pre><code>${code.trim()}</code></pre>`
  );

  // Inline code
  html = html.replace(/`([^`]+)`/g, '<code>$1</code>');

  // Bold + italic
  html = html.replace(/\*\*\*(.+?)\*\*\*/g, '<strong><em>$1</em></strong>');
  html = html.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  html = html.replace(/(?<!\*)\*([^*]+?)\*(?!\*)/g, '<em>$1</em>');

  // Headers
  html = html.replace(/^#{6}\s+(.+)$/gm, '<h6>$1</h6>');
  html = html.replace(/^#{5}\s+(.+)$/gm, '<h5>$1</h5>');
  html = html.replace(/^#{4}\s+(.+)$/gm, '<h4>$1</h4>');
  html = html.replace(/^###\s+(.+)$/gm, '<h3>$1</h3>');
  html = html.replace(/^##\s+(.+)$/gm, '<h2>$1</h2>');
  html = html.replace(/^#\s+(.+)$/gm, '<h1>$1</h1>');

  // Blockquotes
  html = html.replace(/^&gt;\s+(.+)$/gm, '<blockquote>$1</blockquote>');

  // Horizontal rules
  html = html.replace(/^---+$/gm, '<hr>');

  // Unordered lists
  html = html.replace(/^[\-\*]\s+(.+)$/gm, '<li>$1</li>');
  html = html.replace(/((?:<li>.*<\/li>\n?)+)/g, '<ul>$1</ul>');

  // Ordered lists
  html = html.replace(/^\d+\.\s+(.+)$/gm, '<li>$1</li>');

  // Links
  html = html.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');

  // Paragraphs
  html = html.replace(/\n\n+/g, '</p><p>');
  html = html.replace(/(?<!<\/pre>)\n(?!<)/g, '<br>');

  html = '<p>' + html + '</p>';

  // Clean up
  html = html.replace(/<p>\s*<\/p>/g, '');
  html = html.replace(/<p>\s*(<(?:pre|h[1-6]|ul|ol|blockquote|hr)[\s>])/g, '$1');
  html = html.replace(/(<\/(?:pre|h[1-6]|ul|ol|blockquote|hr)>)\s*<\/p>/g, '$1');

  return html;
}
