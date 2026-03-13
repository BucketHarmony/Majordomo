/**
 * Tab 3: Subsystems Dashboard — 5 panels for health, watcher, curator, LLM, scheduler.
 */

import { api } from './api.js';

let pollTimer = null;

export function initSubsystems() {
  const panel = document.getElementById('tab-subsystems');
  panel.innerHTML = `
    <div class="sub-grid">
      <div class="sub-panel" id="sub-health">
        <h3>Health</h3>
        <div id="sub-health-body" class="dim">Loading...</div>
      </div>
      <div class="sub-panel" id="sub-watcher">
        <h3>Watcher</h3>
        <div id="sub-watcher-body" class="dim">Loading...</div>
      </div>
      <div class="sub-panel" id="sub-memory">
        <h3>Memory Curator</h3>
        <div id="sub-memory-body" class="dim">Loading...</div>
      </div>
      <div class="sub-panel" id="sub-llm">
        <h3>LLM Gateway</h3>
        <div id="sub-llm-body" class="dim">Loading...</div>
      </div>
      <div class="sub-panel" id="sub-scheduler">
        <h3>Scheduler</h3>
        <div id="sub-scheduler-body" class="dim">Loading...</div>
      </div>
    </div>
  `;
}

async function refreshAll() {
  await Promise.allSettled([
    refreshHealth(),
    refreshWatcher(),
    refreshMemory(),
    refreshLLM(),
    refreshScheduler(),
  ]);
}

async function refreshHealth() {
  const el = document.getElementById('sub-health-body');
  try {
    const h = await api.get('/health');
    const upHrs = (h.uptime_seconds / 3600).toFixed(1);
    const dbMB = (h.db_size_bytes / (1024 * 1024)).toFixed(2);
    const lastEv = h.last_event_timestamp ? fmtTime(h.last_event_timestamp) : 'none';
    el.innerHTML = `
      <div class="stat-row"><span class="label">Status</span><span class="value ok">${h.status}</span></div>
      <div class="stat-row"><span class="label">Uptime</span><span class="value">${upHrs} hrs</span></div>
      <div class="stat-row"><span class="label">Events</span><span class="value">${h.event_count.toLocaleString()}</span></div>
      <div class="stat-row"><span class="label">Last Event</span><span class="value">${lastEv}</span></div>
      <div class="stat-row"><span class="label">DB Size</span><span class="value">${dbMB} MB</span></div>
      <div class="stat-row"><span class="label">Circuit Breaker</span><span class="value ${h.circuit_breaker_state === 'CLOSED' ? 'ok' : 'error'}">${h.circuit_breaker_state}</span></div>
    `;
  } catch (err) {
    el.innerHTML = `<div style="color:var(--red)">Error: ${esc(err.message)}</div>`;
  }
}

async function refreshWatcher() {
  const el = document.getElementById('sub-watcher-body');
  try {
    const cfg = await api.get('/watcher/config');
    const rows = [];
    rows.push(statRow('Enabled', cfg.enabled ? 'Yes' : 'No', cfg.enabled ? 'ok' : 'warn'));

    // Show trigger configs
    if (cfg.triggers) {
      for (const [name, trigger] of Object.entries(cfg.triggers)) {
        const enabled = trigger.enabled !== false;
        rows.push(statRow(name, enabled ? 'active' : 'disabled', enabled ? 'ok' : ''));
      }
    }

    // Count recent assessments
    try {
      const now = new Date();
      const hourAgo = new Date(now - 3600000).toISOString();
      const assessments = await api.get(`/bus/log?type=assessment&since=${hourAgo}&lod=0&limit=50`);
      rows.push(statRow('Assessments (1h)', String(assessments.length)));
    } catch { /* ok */ }

    el.innerHTML = rows.join('');
  } catch (err) {
    el.innerHTML = `<div style="color:var(--red)">Error: ${esc(err.message)}</div>`;
  }
}

async function refreshMemory() {
  const el = document.getElementById('sub-memory-body');
  try {
    const cfg = await api.get('/config/memory');
    const rows = [];
    rows.push(statRow('Enabled', cfg.enabled ? 'Yes' : 'No', cfg.enabled ? 'ok' : 'warn'));
    rows.push(statRow('Threshold', String(cfg.base_importance_threshold)));
    rows.push(statRow('Decay Factor', String(cfg.decay_factor)));
    rows.push(statRow('Max/Exchange', String(cfg.max_per_exchange)));
    rows.push(statRow('Urgent Override', String(cfg.urgent_override_threshold)));

    // Count decisions today
    try {
      const today = new Date();
      today.setHours(0, 0, 0, 0);
      const decisions = await api.get(`/bus/log?type=memory_decision&since=${today.toISOString()}&lod=0&limit=200`);
      rows.push(statRow('Decisions Today', String(decisions.length)));
    } catch { /* ok */ }

    el.innerHTML = rows.join('');
  } catch (err) {
    el.innerHTML = `<div style="color:var(--red)">Error: ${esc(err.message)}</div>`;
  }
}

async function refreshLLM() {
  const el = document.getElementById('sub-llm-body');
  try {
    const [costs, cb, budget, cfg] = await Promise.all([
      api.get('/llm/costs?period=day'),
      api.get('/llm/circuit-breaker'),
      api.get('/llm/budget'),
      api.get('/llm/config'),
    ]);

    const cbClass = cb.state === 'CLOSED' ? 'ok' : cb.state === 'OPEN' ? 'error' : 'warn';
    const costPct = budget.max_cost_per_day > 0
      ? ((costs.total_cost_dollars || 0) / budget.max_cost_per_day * 100).toFixed(1)
      : '0';

    el.innerHTML = `
      <div class="stat-row"><span class="label">Model</span><span class="value">${cfg.model}</span></div>
      <div class="stat-row"><span class="label">Dry Run</span><span class="value ${cfg.dry_run ? 'warn' : ''}">${cfg.dry_run ? 'ON' : 'off'}</span></div>
      <div class="stat-row"><span class="label">Circuit Breaker</span><span class="value ${cbClass}">${cb.state} (${cb.failure_count} fails)</span></div>
      <div class="stat-row"><span class="label">Calls Today</span><span class="value">${costs.total_calls || 0}</span></div>
      <div class="stat-row"><span class="label">Cost Today</span><span class="value">$${(costs.total_cost_dollars || 0).toFixed(4)}</span></div>
      <div class="stat-row"><span class="label">Budget Used</span><span class="value ${parseFloat(costPct) > 80 ? 'warn' : ''}">${costPct}%</span></div>
      <div class="stat-row"><span class="label">Tokens Today</span><span class="value">${(costs.total_prompt_tokens || 0) + (costs.total_completion_tokens || 0)}</span></div>
      <div class="stat-row"><span class="label">Rate Limit</span><span class="value">${cfg.rate_limit_per_minute}/min</span></div>
    `;
  } catch (err) {
    el.innerHTML = `<div style="color:var(--red)">Error: ${esc(err.message)}</div>`;
  }
}

async function refreshScheduler() {
  const el = document.getElementById('sub-scheduler-body');
  try {
    const [tasks, hb] = await Promise.all([
      api.get('/scheduler/tasks'),
      api.get('/scheduler/heartbeat'),
    ]);

    const rows = [];
    rows.push(statRow('Heartbeat', hb.enabled ? `every ${hb.interval_minutes}m` : 'disabled', hb.enabled ? 'ok' : 'warn'));
    rows.push(statRow('Pending Tasks', String(tasks.length)));

    if (tasks.length > 0) {
      // Sort by wake_at, show next due
      tasks.sort((a, b) => new Date(a.wake_at) - new Date(b.wake_at));
      const next = tasks[0];
      const wakeAt = new Date(next.wake_at);
      const inMin = Math.max(0, Math.round((wakeAt - Date.now()) / 60000));
      rows.push(statRow('Next Due', `${inMin}m — ${esc(next.reason)}`));

      // List up to 5 tasks
      for (const t of tasks.slice(0, 5)) {
        const tWake = new Date(t.wake_at);
        const tMin = Math.max(0, Math.round((tWake - Date.now()) / 60000));
        rows.push(statRow(`  ${t.task_id.substring(0, 8)}`, `${tMin}m: ${esc(t.reason)}`));
      }
      if (tasks.length > 5) {
        rows.push(statRow('', `... and ${tasks.length - 5} more`));
      }
    }

    el.innerHTML = rows.join('');
  } catch (err) {
    el.innerHTML = `<div style="color:var(--red)">Error: ${esc(err.message)}</div>`;
  }
}

export function startSubPolling() {
  refreshAll();
  pollTimer = setInterval(refreshAll, 5000);
}

export function stopSubPolling() {
  clearInterval(pollTimer);
  pollTimer = null;
}

// Helpers
function statRow(label, value, cls = '') {
  return `<div class="stat-row"><span class="label">${label}</span><span class="value ${cls}">${value}</span></div>`;
}

function fmtTime(iso) {
  return new Date(iso).toLocaleTimeString('en-GB', { hour12: false });
}

function esc(str) {
  const d = document.createElement('div');
  d.textContent = str;
  return d.innerHTML;
}
