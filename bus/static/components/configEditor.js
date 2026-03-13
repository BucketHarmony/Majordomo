/**
 * Tab 6: Configuration — accordion sections for all config forms.
 */

import { api, toast } from './api.js';

const SECTIONS = [
  { key: 'memory',      title: 'Memory Curator',  getUrl: '/config/memory',      putUrl: '/config/memory' },
  { key: 'watcher',     title: 'Watcher',         getUrl: '/watcher/config',     putUrl: '/watcher/config' },
  { key: 'llm_budget',  title: 'LLM Budget',      getUrl: '/llm/budget',         putUrl: '/llm/budget' },
  { key: 'llm_config',  title: 'LLM Config',      getUrl: '/llm/config',         putUrl: '/llm/config' },
  { key: 'webhooks',    title: 'Webhooks',         getUrl: '/config/webhooks',    putUrl: '/config/webhooks' },
  { key: 'telegram',    title: 'Telegram Ops',     getUrl: '/config/telegram_ops', putUrl: '/config/telegram_ops' },
  { key: 'subscribers', title: 'Subscribers',      getUrl: '/config/subscribers',  putUrl: '/config/subscribers' },
  { key: 'heartbeat',   title: 'Heartbeat',        getUrl: '/scheduler/heartbeat', putUrl: '/scheduler/heartbeat' },
];

// Define field types per section
const FIELD_DEFS = {
  memory: [
    { key: 'base_importance_threshold', label: 'Base Importance Threshold', type: 'number', step: 0.1 },
    { key: 'decay_factor', label: 'Decay Factor', type: 'number', step: 0.1 },
    { key: 'max_per_exchange', label: 'Max per Exchange', type: 'number', step: 1 },
    { key: 'urgent_override_threshold', label: 'Urgent Override Threshold', type: 'number', step: 0.1 },
    { key: 'enabled', label: 'Enabled', type: 'checkbox' },
  ],
  llm_budget: [
    { key: 'max_tokens_per_call', label: 'Max Tokens/Call', type: 'number', step: 100 },
    { key: 'max_tokens_per_hour', label: 'Max Tokens/Hour', type: 'number', step: 1000 },
    { key: 'max_tokens_per_day', label: 'Max Tokens/Day', type: 'number', step: 10000 },
    { key: 'max_cost_per_day', label: 'Max Cost/Day ($)', type: 'number', step: 0.5 },
  ],
  llm_config: [
    { key: 'model', label: 'Model', type: 'text' },
    { key: 'dry_run', label: 'Dry Run', type: 'checkbox' },
    { key: 'rate_limit_per_minute', label: 'Rate Limit/min', type: 'number', step: 1 },
    { key: 'queue_max_depth', label: 'Queue Max Depth', type: 'number', step: 1 },
    { key: 'timeout_seconds', label: 'Timeout (seconds)', type: 'number', step: 5 },
  ],
  webhooks: [
    { key: 'agent_wake_url', label: 'Agent Wake URL', type: 'text' },
    { key: 'haiku_assessment_url', label: 'Haiku Assessment URL', type: 'text' },
  ],
  heartbeat: [
    { key: 'interval_minutes', label: 'Interval (minutes)', type: 'number', step: 1 },
    { key: 'enabled', label: 'Enabled', type: 'checkbox' },
  ],
};

export function initConfigEditor() {
  const panel = document.getElementById('tab-config');

  let html = '<div class="accordion">';
  for (const section of SECTIONS) {
    html += `
      <div class="accordion-item" data-section="${section.key}">
        <div class="accordion-header">
          <span>${section.title}</span>
          <span class="accordion-arrow">&#9654;</span>
        </div>
        <div class="accordion-body">
          <div id="cfg-${section.key}-body" class="dim">Click to load...</div>
          <div class="mt-8 btn-group">
            <button class="btn btn-sm btn-primary cfg-save" data-section="${section.key}">Save</button>
            <button class="btn btn-sm cfg-reload" data-section="${section.key}">Reload</button>
          </div>
        </div>
      </div>
    `;
  }
  html += '</div>';
  panel.innerHTML = html;

  // Accordion toggle + lazy load
  panel.querySelectorAll('.accordion-header').forEach(header => {
    header.addEventListener('click', () => {
      const item = header.parentElement;
      const wasOpen = item.classList.contains('open');
      // Close all
      panel.querySelectorAll('.accordion-item').forEach(i => i.classList.remove('open'));
      if (!wasOpen) {
        item.classList.add('open');
        loadSection(item.dataset.section);
      }
    });
  });

  // Save/Reload buttons
  panel.querySelectorAll('.cfg-save').forEach(btn => {
    btn.addEventListener('click', () => saveSection(btn.dataset.section));
  });
  panel.querySelectorAll('.cfg-reload').forEach(btn => {
    btn.addEventListener('click', () => loadSection(btn.dataset.section));
  });
}

async function loadSection(key) {
  const section = SECTIONS.find(s => s.key === key);
  const body = document.getElementById(`cfg-${key}-body`);
  body.innerHTML = '<div class="dim">Loading...</div>';

  try {
    const data = await api.get(section.getUrl);
    const fields = FIELD_DEFS[key];

    if (fields) {
      // Render typed form fields
      let html = '';
      for (const f of fields) {
        const val = data[f.key];
        if (f.type === 'checkbox') {
          html += `
            <div class="form-group">
              <label style="display:flex;align-items:center;gap:8px;text-transform:none">
                <input type="checkbox" id="cfg-${key}-${f.key}" ${val ? 'checked' : ''}> ${f.label}
              </label>
            </div>
          `;
        } else if (f.type === 'number') {
          html += `
            <div class="form-group">
              <label>${f.label}</label>
              <input type="number" id="cfg-${key}-${f.key}" value="${val ?? ''}" step="${f.step || 1}">
            </div>
          `;
        } else {
          html += `
            <div class="form-group">
              <label>${f.label}</label>
              <input type="text" id="cfg-${key}-${f.key}" value="${esc(String(val ?? ''))}">
            </div>
          `;
        }
      }
      body.innerHTML = html;
    } else {
      // Generic JSON editor for sections without field defs (watcher, telegram, subscribers)
      body.innerHTML = `
        <div class="form-group">
          <label>JSON Configuration</label>
          <textarea id="cfg-${key}-json" style="min-height:200px">${esc(JSON.stringify(data, null, 2))}</textarea>
        </div>
      `;
    }
  } catch (err) {
    body.innerHTML = `<div style="color:var(--red)">Error: ${esc(err.message)}</div>`;
  }
}

async function saveSection(key) {
  const section = SECTIONS.find(s => s.key === key);
  const fields = FIELD_DEFS[key];

  try {
    let payload;
    if (fields) {
      // Build from typed fields
      payload = {};
      for (const f of fields) {
        const el = document.getElementById(`cfg-${key}-${f.key}`);
        if (!el) continue;
        if (f.type === 'checkbox') {
          payload[f.key] = el.checked;
        } else if (f.type === 'number') {
          payload[f.key] = parseFloat(el.value);
        } else {
          payload[f.key] = el.value;
        }
      }
    } else {
      // Parse JSON
      const textarea = document.getElementById(`cfg-${key}-json`);
      payload = JSON.parse(textarea.value);
    }

    await api.put(section.putUrl, payload);
    toast(`${section.title} saved`, 'success');
    // Reload to confirm
    await loadSection(key);
  } catch (err) {
    toast(`Save failed: ${err.message}`, 'error');
  }
}

function esc(str) {
  const d = document.createElement('div');
  d.textContent = str;
  return d.innerHTML;
}
