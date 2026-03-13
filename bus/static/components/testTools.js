/**
 * Tab 4: Manual Testing — event publisher, quick scenarios, task creator.
 */

import { api, toast } from './api.js';

const SOURCES = ['sensor','human','prime_agent','watcher','memory_curator','heartbeat','scheduler','llm_gateway'];
const TYPES = ['sensor_reading','message','response','assessment','memory_decision','pulse','scheduled_wake','llm_call','observation','question','task','reflection','recall_query'];
const PRIORITIES = ['routine','notable','urgent'];

export function initTestTools() {
  const panel = document.getElementById('tab-tools');
  panel.innerHTML = `
    <!-- Event Publisher -->
    <div class="card">
      <div class="card-header">
        <span class="card-title">Publish Event</span>
      </div>
      <div class="form-row-3">
        <div class="form-group">
          <label>Source</label>
          <select id="pub-source">${SOURCES.map(s => `<option value="${s}">${s}</option>`).join('')}</select>
        </div>
        <div class="form-group">
          <label>Type</label>
          <select id="pub-type">${TYPES.map(t => `<option value="${t}">${t}</option>`).join('')}</select>
        </div>
        <div class="form-group">
          <label>Priority</label>
          <select id="pub-priority">${PRIORITIES.map(p => `<option value="${p}">${p}</option>`).join('')}</select>
        </div>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label>Parent ID (optional)</label>
          <input type="text" id="pub-parent" placeholder="e.g. abc123...">
        </div>
        <div class="form-group">
          <label>LOD 0 (summary text)</label>
          <input type="text" id="pub-lod0" placeholder="Brief summary of the event">
        </div>
      </div>
      <div class="collapsible" id="pub-lod-extra">
        <div class="collapsible-header" onclick="this.parentElement.classList.toggle('open')">
          &#9654; LOD 1-3 (optional JSON)
        </div>
        <div class="collapsible-body">
          <div class="form-group">
            <label>LOD 1 (structured context)</label>
            <textarea id="pub-lod1" placeholder='{"key": "value"}'></textarea>
          </div>
          <div class="form-group">
            <label>LOD 2 (full detail)</label>
            <textarea id="pub-lod2" placeholder='{"key": "value"}'></textarea>
          </div>
          <div class="form-group">
            <label>LOD 3 (raw)</label>
            <textarea id="pub-lod3" placeholder='{"key": "value"}'></textarea>
          </div>
        </div>
      </div>
      <div class="mt-8">
        <button id="pub-submit" class="btn btn-primary">Publish Event</button>
        <span id="pub-result" class="dim" style="margin-left:12px"></span>
      </div>
    </div>

    <!-- Quick Scenarios -->
    <div class="card">
      <div class="card-header">
        <span class="card-title">Quick Scenarios</span>
      </div>
      <div class="scenario-grid">
        <button class="scenario-btn" data-scenario="motion">Motion Spike (25)</button>
        <button class="scenario-btn" data-scenario="person_left">Person Left</button>
        <button class="scenario-btn" data-scenario="message">Send Message</button>
        <button class="scenario-btn" data-scenario="response">Agent Response</button>
        <button class="scenario-btn" data-scenario="gpu_hot">GPU Overheat (85C)</button>
      </div>
      <div id="scenario-input" class="mt-8 hidden">
        <div class="form-group">
          <label id="scenario-input-label">Text</label>
          <input type="text" id="scenario-input-text" placeholder="">
        </div>
      </div>
      <div id="scenario-result" class="mt-8 dim"></div>
    </div>

    <!-- Task Creator -->
    <div class="card">
      <div class="card-header">
        <span class="card-title">Schedule Task</span>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label>Wake in (minutes)</label>
          <input type="number" id="task-minutes" value="5" min="1">
        </div>
        <div class="form-group">
          <label>Or absolute time</label>
          <input type="datetime-local" id="task-wakeat">
        </div>
      </div>
      <div class="form-row">
        <div class="form-group">
          <label>Reason</label>
          <input type="text" id="task-reason" placeholder="Why should the agent wake?">
        </div>
        <div class="form-group">
          <label>Priority</label>
          <select id="task-priority">${PRIORITIES.map(p => `<option value="${p}">${p}</option>`).join('')}</select>
        </div>
      </div>
      <div class="form-group">
        <label>Context JSON (optional)</label>
        <textarea id="task-context" placeholder='{"key": "value"}'></textarea>
      </div>
      <div class="mt-8">
        <button id="task-submit" class="btn btn-primary">Create Task</button>
        <span id="task-result" class="dim" style="margin-left:12px"></span>
      </div>
    </div>
  `;

  // Event publisher
  document.getElementById('pub-submit').addEventListener('click', publishEvent);

  // Scenario buttons
  document.querySelectorAll('.scenario-btn').forEach(btn => {
    btn.addEventListener('click', () => runScenario(btn.dataset.scenario));
  });

  // Task creator
  document.getElementById('task-submit').addEventListener('click', createTask);
}

async function publishEvent() {
  const resultEl = document.getElementById('pub-result');
  resultEl.textContent = 'Publishing...';

  try {
    const body = {
      source: document.getElementById('pub-source').value,
      type: document.getElementById('pub-type').value,
      priority: document.getElementById('pub-priority').value,
      lod_0: document.getElementById('pub-lod0').value,
    };

    const parentId = document.getElementById('pub-parent').value.trim();
    if (parentId) body.parent_id = parentId;

    const lod1 = document.getElementById('pub-lod1').value.trim();
    if (lod1) body.lod_1 = JSON.parse(lod1);

    const lod2 = document.getElementById('pub-lod2').value.trim();
    if (lod2) body.lod_2 = JSON.parse(lod2);

    const lod3 = document.getElementById('pub-lod3').value.trim();
    if (lod3) body.lod_3 = JSON.parse(lod3);

    const result = await api.post('/bus/event', body);
    resultEl.innerHTML = `Published: <span class="mono">${result.id}</span>`;
    toast('Event published', 'success');
  } catch (err) {
    resultEl.textContent = `Error: ${err.message}`;
    toast(`Publish failed: ${err.message}`, 'error');
  }
}

let lastHumanId = null;

async function runScenario(name) {
  const resultEl = document.getElementById('scenario-result');
  const inputArea = document.getElementById('scenario-input');
  const inputLabel = document.getElementById('scenario-input-label');
  const inputText = document.getElementById('scenario-input-text');

  // For scenarios needing text input, show it and wait for re-click
  if ((name === 'message' || name === 'response') && inputArea.classList.contains('hidden')) {
    inputArea.classList.remove('hidden');
    inputLabel.textContent = name === 'message' ? 'Message text' : 'Response text';
    inputText.placeholder = name === 'message' ? '[TEST] Hello, how are things?' : '[TEST] All is well, quiet evening.';
    inputText.focus();
    inputText.dataset.scenario = name;
    // Add one-time enter handler
    inputText.onkeydown = (e) => {
      if (e.key === 'Enter') executeScenario(name);
    };
    resultEl.textContent = 'Enter text and press Enter, or click the button again';
    return;
  }

  await executeScenario(name);
}

async function executeScenario(name) {
  const resultEl = document.getElementById('scenario-result');
  const inputText = document.getElementById('scenario-input-text');
  resultEl.textContent = 'Sending...';

  try {
    let result;
    switch (name) {
      case 'motion':
        result = await api.post('/bus/event', {
          source: 'sensor', type: 'sensor_reading', priority: 'routine',
          lod_0: '[TEST] Motion detected: level 25',
          lod_1: { motion_level: 25, person_count: 1 },
          lod_2: { motion_level: 25, person_count: 1, zones: { front_door: 25 } },
        });
        break;
      case 'person_left':
        result = await api.post('/bus/event', {
          source: 'sensor', type: 'sensor_reading', priority: 'notable',
          lod_0: '[TEST] Person count dropped to 0',
          lod_1: { motion_level: 0, person_count: 0 },
        });
        break;
      case 'message': {
        const text = inputText.value || '[TEST] Hello, how are things?';
        const tagged = text.startsWith('[TEST]') ? text : '[TEST] ' + text;
        result = await api.post('/bus/event', {
          source: 'human', type: 'message', priority: 'routine',
          lod_0: tagged,
          lod_1: { text: tagged, channel: 'dashboard' },
        });
        lastHumanId = result.id;
        document.getElementById('scenario-input').classList.add('hidden');
        break;
      }
      case 'response': {
        const text = inputText.value || '[TEST] All is well. Quiet evening so far.';
        const tagged = text.startsWith('[TEST]') ? text : '[TEST] ' + text;
        const body = {
          source: 'prime_agent', type: 'response', priority: 'routine',
          lod_0: tagged,
          lod_1: { text: tagged, model: 'claude-sonnet-4-5-20250929' },
        };
        if (lastHumanId) body.parent_id = lastHumanId;
        result = await api.post('/bus/event', body);
        document.getElementById('scenario-input').classList.add('hidden');
        break;
      }
      case 'gpu_hot':
        result = await api.post('/bus/event', {
          source: 'sensor', type: 'sensor_reading', priority: 'urgent',
          lod_0: '[TEST] GPU temperature critical: 85C',
          lod_1: { gpu_temp: 85, gpu_load: 95, fan_speed: 100 },
          lod_2: { gpu_temp: 85, gpu_load: 95, fan_speed: 100, gpu_memory_used: 22000, gpu_memory_total: 24576 },
        });
        break;
    }
    if (result) {
      resultEl.innerHTML = `Sent! ID: <span class="mono">${result.id}</span>`;
      toast(`Scenario "${name}" sent`, 'success');
    }
  } catch (err) {
    resultEl.textContent = `Error: ${err.message}`;
    toast(`Scenario failed: ${err.message}`, 'error');
  }
}

async function createTask() {
  const resultEl = document.getElementById('task-result');
  resultEl.textContent = 'Creating...';

  try {
    const body = {
      reason: document.getElementById('task-reason').value || '[TEST] Manual test task',
      priority: document.getElementById('task-priority').value,
    };

    const wakeAt = document.getElementById('task-wakeat').value;
    const minutes = parseInt(document.getElementById('task-minutes').value);

    if (wakeAt) {
      body.wake_at = new Date(wakeAt).toISOString();
    } else {
      body.wake_in_minutes = minutes;
    }

    const ctxStr = document.getElementById('task-context').value.trim();
    if (ctxStr) body.context = JSON.parse(ctxStr);

    const result = await api.post('/scheduler/task', body);
    resultEl.innerHTML = `Created: <span class="mono">${result.task_id}</span> — wakes at ${new Date(result.wake_at).toLocaleTimeString()}`;
    toast('Task created', 'success');
  } catch (err) {
    resultEl.textContent = `Error: ${err.message}`;
    toast(`Task creation failed: ${err.message}`, 'error');
  }
}
