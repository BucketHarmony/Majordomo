/**
 * Tab 8: Scheduler — task list, create/cancel, executions, heartbeat.
 */

import { api, toast } from './api.js';
import { escHtml } from './utils.js';

let pollTimer = null;

export function initScheduler() {
  const panel = document.getElementById('tab-scheduler');
  panel.innerHTML = `
    <div class="toolbar">
      <select id="sched-status-filter">
        <option value="">All Statuses</option>
        <option value="pending">Pending</option>
        <option value="fired">Fired</option>
        <option value="cancelled">Cancelled</option>
        <option value="expired">Expired</option>
      </select>
      <select id="sched-priority-filter">
        <option value="">All Priorities</option>
        <option value="routine">Routine</option>
        <option value="notable">Notable</option>
        <option value="urgent">Urgent</option>
      </select>
      <div style="flex:1"></div>
      <button class="btn btn-primary" id="sched-create-btn">+ Create Task</button>
    </div>

    <div class="card">
      <div class="card-header">
        <span class="card-title">Scheduled Tasks</span>
        <span id="sched-count" class="dim" style="font-size:12px"></span>
      </div>
      <div class="table-wrap" style="max-height:calc(100vh - 380px)">
        <table class="event-table" id="sched-table">
          <thead>
            <tr>
              <th>Status</th>
              <th>Priority</th>
              <th>Reason</th>
              <th>Wake At</th>
              <th>Created By</th>
              <th>Recurrence</th>
              <th></th>
            </tr>
          </thead>
          <tbody id="sched-tbody"></tbody>
        </table>
      </div>
    </div>

    <div class="card">
      <div class="card-header">
        <span class="card-title">Recent Executions</span>
      </div>
      <div id="sched-executions" class="dim">Loading...</div>
    </div>

    <div class="card">
      <div class="card-header">
        <span class="card-title">Heartbeat</span>
      </div>
      <div id="sched-heartbeat" class="dim">Loading...</div>
    </div>
  `;

  document.getElementById('sched-status-filter').addEventListener('change', refreshTasks);
  document.getElementById('sched-priority-filter').addEventListener('change', refreshTasks);
  document.getElementById('sched-create-btn').addEventListener('click', openCreateModal);
}

// === Refresh Tasks ===

async function refreshTasks() {
  const tbody = document.getElementById('sched-tbody');
  const countEl = document.getElementById('sched-count');
  const status = document.getElementById('sched-status-filter').value;
  const priorityFilter = document.getElementById('sched-priority-filter').value;

  try {
    let url = '/scheduler/all?limit=200&order=desc';
    if (status) url += `&status=${status}`;
    const tasks = await api.get(url);

    const filtered = priorityFilter
      ? tasks.filter(t => t.priority === priorityFilter)
      : tasks;

    countEl.textContent = `${filtered.length} task${filtered.length !== 1 ? 's' : ''}`;

    if (filtered.length === 0) {
      tbody.innerHTML = `<tr><td colspan="7" style="text-align:center;color:var(--text-dim);padding:20px">No tasks found</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered.map(t => {
      const wakeAt = new Date(t.wake_at);
      const now = Date.now();
      const diffMin = Math.round((wakeAt - now) / 60000);
      let wakeLabel;
      if (t.status === 'pending' && diffMin > 0) {
        wakeLabel = `in ${fmtDuration(diffMin)}`;
      } else {
        wakeLabel = fmtDateTime(wakeAt);
      }

      const cancelBtn = t.status === 'pending'
        ? `<button class="btn btn-sm btn-danger sched-cancel-btn" data-id="${escHtml(t.task_id)}">Cancel</button>`
        : '';

      return `
        <tr class="sched-row" data-id="${escHtml(t.task_id)}">
          <td><span class="task-status ${t.status}">${t.status}</span></td>
          <td><span class="priority-dot ${t.priority}"></span> ${t.priority}</td>
          <td style="max-width:300px">${escHtml(t.reason)}</td>
          <td class="ts">${escHtml(wakeLabel)}</td>
          <td>${escHtml(t.created_by)}</td>
          <td>${t.recurrence ? escHtml(t.recurrence) : '<span class="dim">once</span>'}</td>
          <td>${cancelBtn}</td>
        </tr>
      `;
    }).join('');

    // Row click -> detail modal
    tbody.querySelectorAll('.sched-row').forEach(row => {
      row.addEventListener('click', (e) => {
        if (e.target.closest('.sched-cancel-btn')) return;
        const id = row.dataset.id;
        const task = filtered.find(t => t.task_id === id);
        if (task) openDetailModal(task);
      });
    });

    // Cancel buttons
    tbody.querySelectorAll('.sched-cancel-btn').forEach(btn => {
      btn.addEventListener('click', async (e) => {
        e.stopPropagation();
        const id = btn.dataset.id;
        try {
          await api.del(`/scheduler/task/${id}`);
          toast('Task cancelled', 'success');
          refreshTasks();
        } catch (err) {
          toast(`Cancel failed: ${err.message}`, 'error');
        }
      });
    });
  } catch (err) {
    tbody.innerHTML = `<tr><td colspan="7" style="color:var(--red)">${escHtml(err.message)}</td></tr>`;
  }
}

// === Refresh Executions ===

async function refreshExecutions() {
  const el = document.getElementById('sched-executions');
  try {
    const events = await api.get('/bus/log?source=scheduler&type=scheduled_wake&order=desc&limit=20&lod=0');
    if (events.length === 0) {
      el.innerHTML = '<span class="dim">No recent executions</span>';
      return;
    }
    el.innerHTML = `<div class="timeline">${events.map(ev => {
      const time = fmtTime(ev.timestamp);
      const summary = ev.lod_0 || ev.data_lod0 || '(no summary)';
      return `
        <div class="timeline-item">
          <span class="ts">${escHtml(time)}</span>
          &nbsp;
          <span class="type-badge">scheduled_wake</span>
          &nbsp;
          <span>${escHtml(summary)}</span>
        </div>
      `;
    }).join('')}</div>`;
  } catch (err) {
    el.innerHTML = `<div style="color:var(--red)">${escHtml(err.message)}</div>`;
  }
}

// === Refresh Heartbeat ===

async function refreshHeartbeat() {
  const el = document.getElementById('sched-heartbeat');
  try {
    const hb = await api.get('/scheduler/heartbeat');
    el.innerHTML = `
      <div class="stat-row">
        <span class="label">Interval</span>
        <span class="value">every ${hb.interval_minutes}m</span>
      </div>
      <div class="stat-row">
        <span class="label">Status</span>
        <span class="value ${hb.enabled ? 'ok' : 'warn'}">${hb.enabled ? 'Enabled' : 'Disabled'}</span>
      </div>
    `;
  } catch (err) {
    el.innerHTML = `<div style="color:var(--red)">${escHtml(err.message)}</div>`;
  }
}

// === Create Task Modal ===

function openCreateModal() {
  const overlay = document.getElementById('modal-overlay');
  const title = document.getElementById('modal-title');
  const body = document.getElementById('modal-body');
  const tabs = document.querySelector('.modal-tabs');

  title.textContent = 'Create Scheduled Task';
  tabs.style.display = 'none';

  body.innerHTML = `
    <form id="sched-create-form">
      <div class="form-row">
        <div class="form-group">
          <label>Reason</label>
          <input type="text" id="sched-f-reason" required placeholder="[TEST] daily brief check">
        </div>
        <div class="form-group">
          <label>Priority</label>
          <select id="sched-f-priority">
            <option value="routine">routine</option>
            <option value="notable">notable</option>
            <option value="urgent">urgent</option>
          </select>
        </div>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label>Wake At (ISO datetime, optional)</label>
          <input type="datetime-local" id="sched-f-wake-at">
        </div>
        <div class="form-group">
          <label>Or Wake In (minutes)</label>
          <input type="number" id="sched-f-wake-in" min="1" placeholder="e.g. 15">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label>Recurrence</label>
          <select id="sched-f-recurrence">
            <option value="">None (one-shot)</option>
            <option value="hourly">Hourly</option>
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
          </select>
        </div>
        <div class="form-group">
          <label>Expires In (minutes, optional)</label>
          <input type="number" id="sched-f-expires" min="1" placeholder="e.g. 60">
        </div>
      </div>
      <div class="form-group">
        <label>Context (JSON, optional)</label>
        <textarea id="sched-f-context" placeholder='{"key": "value"}'>{}</textarea>
      </div>
      <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:12px">
        <button type="button" class="btn" id="sched-create-cancel">Cancel</button>
        <button type="submit" class="btn btn-primary">Create Task</button>
      </div>
    </form>
  `;

  overlay.classList.remove('hidden');

  document.getElementById('sched-create-cancel').addEventListener('click', () => {
    overlay.classList.add('hidden');
    tabs.style.display = '';
  });

  document.getElementById('sched-create-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const reason = document.getElementById('sched-f-reason').value.trim();
    const priority = document.getElementById('sched-f-priority').value;
    const wakeAt = document.getElementById('sched-f-wake-at').value;
    const wakeIn = document.getElementById('sched-f-wake-in').value;
    const recurrence = document.getElementById('sched-f-recurrence').value || null;
    const expiresIn = document.getElementById('sched-f-expires').value;
    const contextStr = document.getElementById('sched-f-context').value.trim();

    let context = {};
    if (contextStr && contextStr !== '{}') {
      try {
        context = JSON.parse(contextStr);
      } catch {
        toast('Invalid JSON in context field', 'error');
        return;
      }
    }

    const payload = {
      reason,
      priority,
      context,
      created_by: 'web_ui',
    };

    if (wakeAt) {
      payload.wake_at = new Date(wakeAt).toISOString();
    } else if (wakeIn) {
      payload.wake_in_minutes = parseInt(wakeIn, 10);
    }

    if (recurrence) payload.recurrence = recurrence;
    if (expiresIn) payload.expires_in_minutes = parseInt(expiresIn, 10);

    try {
      await api.post('/scheduler/task', payload);
      toast('Task created', 'success');
      overlay.classList.add('hidden');
      tabs.style.display = '';
      refreshTasks();
    } catch (err) {
      toast(`Create failed: ${err.message}`, 'error');
    }
  });
}

// === Detail Modal ===

function openDetailModal(task) {
  const overlay = document.getElementById('modal-overlay');
  const title = document.getElementById('modal-title');
  const body = document.getElementById('modal-body');
  const tabs = document.querySelector('.modal-tabs');

  title.textContent = `Task ${task.task_id.substring(0, 8)}...`;
  tabs.style.display = 'none';

  const wakeAt = fmtDateTime(new Date(task.wake_at));
  const createdAt = task.created_at ? fmtDateTime(new Date(task.created_at)) : 'unknown';
  const expiresAt = task.expires_at ? fmtDateTime(new Date(task.expires_at)) : 'none';

  const cancelSection = task.status === 'pending'
    ? `<div style="margin-top:16px"><button class="btn btn-danger" id="sched-detail-cancel">Cancel This Task</button></div>`
    : '';

  body.innerHTML = `
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:16px">
      <div class="stat-row"><span class="label">Task ID</span><span class="value mono" style="font-size:11px">${escHtml(task.task_id)}</span></div>
      <div class="stat-row"><span class="label">Status</span><span class="value"><span class="task-status ${task.status}">${task.status}</span></span></div>
      <div class="stat-row"><span class="label">Priority</span><span class="value"><span class="priority-dot ${task.priority}"></span> ${task.priority}</span></div>
      <div class="stat-row"><span class="label">Created By</span><span class="value">${escHtml(task.created_by)}</span></div>
      <div class="stat-row"><span class="label">Wake At</span><span class="value ts">${escHtml(wakeAt)}</span></div>
      <div class="stat-row"><span class="label">Created At</span><span class="value ts">${escHtml(createdAt)}</span></div>
      <div class="stat-row"><span class="label">Expires At</span><span class="value ts">${escHtml(expiresAt)}</span></div>
      <div class="stat-row"><span class="label">Recurrence</span><span class="value">${task.recurrence || 'none'}</span></div>
    </div>
    <div class="form-group">
      <label>Reason</label>
      <div style="padding:8px;background:var(--bg);border:1px solid var(--border);border-radius:var(--radius);font-size:13px">${escHtml(task.reason)}</div>
    </div>
    <div class="form-group">
      <label>Context</label>
      <pre>${escHtml(JSON.stringify(task.context, null, 2))}</pre>
    </div>
    ${cancelSection}
  `;

  overlay.classList.remove('hidden');

  const cancelBtn = document.getElementById('sched-detail-cancel');
  if (cancelBtn) {
    cancelBtn.addEventListener('click', async () => {
      try {
        await api.del(`/scheduler/task/${task.task_id}`);
        toast('Task cancelled', 'success');
        overlay.classList.add('hidden');
        tabs.style.display = '';
        refreshTasks();
      } catch (err) {
        toast(`Cancel failed: ${err.message}`, 'error');
      }
    });
  }
}

// === Polling ===

async function refreshAll() {
  await Promise.allSettled([refreshTasks(), refreshExecutions(), refreshHeartbeat()]);
}

export function startSchedulerPolling() {
  refreshAll();
  pollTimer = setInterval(refreshAll, 3000);
}

export function stopSchedulerPolling() {
  clearInterval(pollTimer);
  pollTimer = null;
}

// === Helpers ===

function fmtDateTime(d) {
  const now = new Date();
  const isToday = d.toDateString() === now.toDateString();
  const time = d.toLocaleTimeString('en-GB', { hour12: false, hour: '2-digit', minute: '2-digit' });
  if (isToday) return `${time} today`;
  const yesterday = new Date(now);
  yesterday.setDate(yesterday.getDate() - 1);
  if (d.toDateString() === yesterday.toDateString()) return `${time} yesterday`;
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' }) + ' ' + time;
}

function fmtTime(iso) {
  return new Date(iso).toLocaleTimeString('en-GB', { hour12: false, hour: '2-digit', minute: '2-digit', second: '2-digit' });
}

function fmtDuration(minutes) {
  if (minutes < 60) return `${minutes}m`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m > 0 ? `${h}h ${m}m` : `${h}h`;
}
