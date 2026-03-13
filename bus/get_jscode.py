# Extract and fix the jsCode, save to file for the MCP update
import json

# The current jsCode from the workflow (already fetched)
old_code = '''// Majordomo 0.05: Build system prompt + sensory field from bus context
// NO fetch() calls — all data comes from /bus/agent-context response
const fs = require('fs');
const ctx = $input.first().json;

// Load system prompt
let systemPrompt = '';
try {
  systemPrompt = fs.readFileSync('/home/node/prompts/system-prompt.md', 'utf8');
} catch(e) {
  systemPrompt = 'You are Majordomo, an introspective AI agent. You observe, reflect, and respond thoughtfully.';
}

// Build sensory field
const now = new Date();
const timestamp = now.toLocaleString('en-US', {timeZone: 'America/New_York', weekday: 'short', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'});

// Sensor/room data
let sensorLine = 'No sensor data available';
if (ctx.current && ctx.current.data && typeof ctx.current.data === 'object') {
  const d = ctx.current.data;
  const parts = [];
  if (d.motion_level != null) parts.push(`Motion ${d.motion_level}`);
  if (d.person_count != null) parts.push(`${d.person_count} person(s)`);
  if (d.brightness) parts.push(`${d.brightness}`);
  if (d.faces) parts.push(d.faces);
  if (d.objects) parts.push(d.objects);
  sensorLine = parts.join('. ') || JSON.stringify(d).substring(0, 200);
} else if (ctx.current && typeof ctx.current.data === 'string') {
  sensorLine = ctx.current.data;
}

// Gap summary — bus returns notable_events with {id, timestamp, source, type, summary}
let gapLine = `${(ctx.summary && ctx.summary.total_events) || 0} events since last wake`;
const notable = (ctx.summary && ctx.summary.notable_events) || [];
if (notable.length > 0) {
  gapLine += `. Notable: ${notable.slice(0, 10).map(e => e.summary || '?').join('; ').substring(0, 300)}`;
}'''

new_code = old_code.replace(
    "notable.slice(0, 10).map(e => e.summary || '?')",
    "notable.slice(0, 10).map(e => `[${(e.source || '?').toUpperCase()}] ${e.summary || '?'}`)"
)

if "e.source" in new_code:
    print("OK: Fix applied")
    # Show the changed line
    for line in new_code.split('\n'):
        if 'e.source' in line:
            print(f"  {line.strip()}")
else:
    print("ERROR: Fix not applied")
