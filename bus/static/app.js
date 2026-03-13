/**
 * Majordomo Dashboard — entry point.
 * Tab router, polling manager, health bar.
 */

import { api, toast } from './components/api.js';
import { initEventStream, startEventPolling, stopEventPolling, openLodModal } from './components/eventStream.js';
import { initChatView, startChatPolling, stopChatPolling } from './components/chatView.js';
import { initSubsystems, startSubPolling, stopSubPolling } from './components/subsystems.js';
import { initTestTools } from './components/testTools.js';
import { initChainViewer } from './components/chainViewer.js';
import { initConfigEditor } from './components/configEditor.js';
import { initBusChat, startBusChatPolling, stopBusChatPolling } from './components/busChatView.js';
import { initScheduler, startSchedulerPolling, stopSchedulerPolling } from './components/schedulerView.js';

let currentTab = 'events';
let healthTimer = null;

// === Tab Router ===

function switchTab(tab) {
  currentTab = tab;

  // Update nav buttons
  document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.classList.toggle('active', btn.dataset.tab === tab);
  });

  // Show/hide panels
  document.querySelectorAll('.tab-panel').forEach(panel => {
    panel.classList.toggle('active', panel.id === `tab-${tab}`);
  });

  // Start/stop polling per tab
  stopEventPolling();
  stopChatPolling();
  stopSubPolling();
  stopBusChatPolling();
  stopSchedulerPolling();

  if (tab === 'events') startEventPolling();
  else if (tab === 'chat') startChatPolling();
  else if (tab === 'subsystems') startSubPolling();
  else if (tab === 'buschat') startBusChatPolling();
  else if (tab === 'scheduler') startSchedulerPolling();
}

// === Health Status Bar ===

async function pollHealth() {
  try {
    const h = await api.get('/health');
    const dot = document.getElementById('health-status');
    const text = document.getElementById('health-text');
    dot.className = 'status-dot connected';
    dot.title = 'Connected';
    const upMin = Math.floor(h.uptime_seconds / 60);
    text.textContent = `${h.event_count} events | ${upMin}m up | CB: ${h.circuit_breaker_state}`;
  } catch {
    document.getElementById('health-status').className = 'status-dot disconnected';
    document.getElementById('health-status').title = 'Disconnected';
    document.getElementById('health-text').textContent = 'disconnected';
  }
}

// === Page Visibility ===

function onVisibilityChange() {
  if (document.hidden) {
    stopEventPolling();
    stopChatPolling();
    stopSubPolling();
    stopBusChatPolling();
    stopSchedulerPolling();
  } else {
    switchTab(currentTab);
  }
}

// === Init ===

function init() {
  // Nav clicks
  document.querySelectorAll('.tab-btn').forEach(btn => {
    btn.addEventListener('click', () => switchTab(btn.dataset.tab));
  });

  // Modal close
  document.getElementById('modal-close').addEventListener('click', () => {
    document.getElementById('modal-overlay').classList.add('hidden');
  });
  document.getElementById('modal-overlay').addEventListener('click', (e) => {
    if (e.target === e.currentTarget) {
      e.currentTarget.classList.add('hidden');
    }
  });

  // Prompt overlay close (backdrop click)
  document.getElementById('prompt-overlay').addEventListener('click', (e) => {
    if (e.target === e.currentTarget) {
      e.currentTarget.classList.add('hidden');
    }
  });

  // Keyboard shortcut for modals
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      document.getElementById('modal-overlay').classList.add('hidden');
      document.getElementById('prompt-overlay').classList.add('hidden');
    }
  });

  // Init all tabs
  initEventStream();
  initChatView();
  initSubsystems();
  initTestTools();
  initChainViewer();
  initConfigEditor();
  initBusChat();
  initScheduler();

  // Start health polling
  pollHealth();
  healthTimer = setInterval(pollHealth, 5000);

  // Visibility API
  document.addEventListener('visibilitychange', onVisibilityChange);

  // Start default tab
  switchTab('events');
}

document.addEventListener('DOMContentLoaded', init);
