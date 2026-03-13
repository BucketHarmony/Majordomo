"""Build Majordomo Alpha 0.07 workflow from 0.06 backup."""
import json

w = json.load(open(r"E:\AI\majordomo\artifacts\workflow_backup_0.06.json"))

# -- 1. New tool nodes --

BASE_URL = "http://host.docker.internal:8300/tools/artifacts"

new_tools = [
    {
        "id": "tool-artifacts-read",
        "name": "Artifacts Read",
        "parameters": {
            "method": "GET",
            "optimizeResponse": True,
            "parametersQuery": {
                "values": [
                    {"name": "path", "valueProvider": "modelRequired"}
                ]
            },
            "responseType": "json",
            "sendQuery": True,
            "specifyQuery": "keypair",
            "toolDescription": (
                "Read a file from the artifact knowledge base. Use this to read project READMEs, "
                "goals, decisions, open questions, and assets. Returns the full file content.\n\n"
                "Query parameters:\n"
                '- path (required): Relative path within the artifacts repo, e.g. '
                '"projects/majordomo/README.md" or "projects/majordomo/decisions/0001-use-sqlite.md" '
                'or "CONVENTIONS.md".'
            ),
            "url": f"{BASE_URL}/read"
        },
        "position": [1020, 1620],
        "type": "@n8n/n8n-nodes-langchain.toolHttpRequest",
        "typeVersion": 1.1
    },
    {
        "id": "tool-artifacts-write",
        "name": "Artifacts Write",
        "parameters": {
            "method": "POST",
            "optimizeResponse": True,
            "parametersBody": {
                "values": [
                    {"name": "path", "valueProvider": "modelRequired"},
                    {"name": "content", "valueProvider": "modelRequired"},
                    {"name": "commit_message", "valueProvider": "modelOptional"}
                ]
            },
            "responseType": "json",
            "sendBody": True,
            "specifyBody": "keypair",
            "toolDescription": (
                "Write or update a file in the artifact knowledge base. Auto-commits to git. "
                "Use this to record goals, decisions, open questions, and assets for any project. "
                "Follow the naming conventions: goals and decisions use 4-digit prefix (0001-name.md), "
                "open questions and assets use descriptive names. Include YAML frontmatter.\n\n"
                "Body fields:\n"
                '- path (required): Relative path, e.g. "projects/majordomo/goals/0007-artifact-system.md"\n'
                "- content (required): Full file content (markdown with frontmatter). Max 100KB.\n"
                "- commit_message (optional): Git commit message. Auto-generated if omitted."
            ),
            "url": f"{BASE_URL}/write"
        },
        "position": [1260, 1620],
        "type": "@n8n/n8n-nodes-langchain.toolHttpRequest",
        "typeVersion": 1.1
    },
    {
        "id": "tool-artifacts-search",
        "name": "Artifacts Search",
        "parameters": {
            "method": "GET",
            "optimizeResponse": True,
            "parametersQuery": {
                "values": [
                    {"name": "q", "valueProvider": "modelRequired"},
                    {"name": "prefix", "valueProvider": "modelOptional"},
                    {"name": "limit", "valueProvider": "modelOptional"}
                ]
            },
            "responseType": "json",
            "sendQuery": True,
            "specifyQuery": "keypair",
            "toolDescription": (
                "Search the artifact knowledge base for content matching a query. Uses git grep "
                "(fast, case-insensitive). Returns matching lines with file paths and line numbers.\n\n"
                "Query parameters:\n"
                "- q (required): Search term or phrase.\n"
                '- prefix (optional): Scope search to a directory, e.g. "projects/majordomo" '
                'or "projects/majordomo/decisions".\n'
                "- limit (optional): Max results, 1-200, default 50."
            ),
            "url": f"{BASE_URL}/search"
        },
        "position": [1500, 1620],
        "type": "@n8n/n8n-nodes-langchain.toolHttpRequest",
        "typeVersion": 1.1
    },
    {
        "id": "tool-artifacts-list",
        "name": "Artifacts List",
        "parameters": {
            "method": "GET",
            "optimizeResponse": True,
            "parametersQuery": {
                "values": [
                    {"name": "prefix", "valueProvider": "modelOptional"}
                ]
            },
            "responseType": "json",
            "sendQuery": True,
            "specifyQuery": "keypair",
            "toolDescription": (
                "List files and directories in the artifact knowledge base. Use this to discover "
                "what projects, goals, decisions, and assets exist.\n\n"
                "Query parameters:\n"
                '- prefix (optional): Directory to list, e.g. "projects" or '
                '"projects/majordomo/goals". Empty = root directory.'
            ),
            "url": f"{BASE_URL}/list"
        },
        "position": [1740, 1620],
        "type": "@n8n/n8n-nodes-langchain.toolHttpRequest",
        "typeVersion": 1.1
    },
]

w["nodes"].extend(new_tools)

# -- 2. Connect new tools to agent --

for tool in new_tools:
    w["connections"][tool["name"]] = {
        "ai_tool": [[{"node": "Introspective Agent", "type": "ai_tool", "index": 0}]]
    }

# -- 3. Update sticky note --

for n in w["nodes"]:
    if n["name"] == "Majordomo Alpha 0.06":
        n["name"] = "Majordomo Alpha 0.07"
        n["parameters"]["content"] = """# Majordomo Alpha 0.07
## Artifact Knowledge Base

### What changed from 0.06
- **Artifacts Read** tool \u2014 read any file from the project knowledge base
- **Artifacts Write** tool \u2014 create/update goals, decisions, open questions, assets (auto-commits to git)
- **Artifacts Search** tool \u2014 search across all projects via git grep
- **Artifacts List** tool \u2014 browse directory structure
- Bus endpoints: `GET /tools/artifacts/read`, `POST /tools/artifacts/write`, `GET /tools/artifacts/search`, `GET /tools/artifacts/list`
- Artifact repo at `E:\\AI\\majordomo\\artifacts\\` bind-mounted into bus container
- Protected files: CONVENTIONS.md and _templates/* are read-only via API
- All writes auto-commit with project-prefixed messages
- Sensory field now includes artifacts availability notice

### Pipeline
```
Webhook (POST /webhook/majordomo)
  -> Extract Input -> Fetch Bus Context
  -> Build Agent Prompt -> Introspective Agent
  -> Prep Response (full text reconstruction)
  -> Publish to Bus -> Format Response
  -> Respond to Webhook
```

### Agent Tools (21)
| Tool | Endpoint | Purpose |
|------|----------|--------|
| Recall Memory | GET /memory/search | Long-term hybrid memory search |
| Search Events | GET /bus/search | Keyword search event log |
| Get Event Detail | GET /bus/event/{id} | Drill into event at higher LOD |
| Query Event Log | GET /bus/log | Filtered event queries |
| Publish Event | POST /bus/event | Record observations/questions/tasks |
| Schedule Task | POST /scheduler/task | Schedule future wake-ups |
| List Scheduled Tasks | GET /scheduler/tasks | Review upcoming tasks |
| Update Task | PUT /scheduler/task/{id} | Modify pending tasks |
| Cancel Task | DELETE /scheduler/task/{id} | Remove unneeded tasks |
| Get Causal Chain | GET /bus/chain/{id} | Trace event relationships |
| Get Temporal Context | GET /bus/context/{id} | Activity around an event |
| Check LLM Costs | GET /llm/costs | Monitor API spending |
| Check Health | GET /health | System status check |
| Web Search | GET /tools/search | DuckDuckGo web search |
| Check Time | GET /tools/time | Current time, sunrise/sunset |
| Remember | POST /tools/remember | Store memory directly |
| Send Discord | POST /tools/discord | Post to Discord channels |
| **Artifacts Read** | **GET /tools/artifacts/read** | **Read project knowledge base files** |
| **Artifacts Write** | **POST /tools/artifacts/write** | **Create/update goals, decisions, questions** |
| **Artifacts Search** | **GET /tools/artifacts/search** | **Search across all project artifacts** |
| **Artifacts List** | **GET /tools/artifacts/list** | **Browse artifact directory structure** |"""
        n["parameters"]["height"] = 1280
        # Fix connections key
        if "Majordomo Alpha 0.06" in w["connections"]:
            w["connections"]["Majordomo Alpha 0.07"] = w["connections"].pop("Majordomo Alpha 0.06")
        break

# -- 4. Update workflow name --

w["name"] = "Majordomo Alpha 0.07"

# -- 5. Update Build Agent Prompt --

for n in w["nodes"]:
    if n["name"] == "Build Agent Prompt":
        code = n["parameters"]["jsCode"]
        # Add artifacts awareness line before memories section
        code = code.replace(
            "// Memories\nlet memoriesSection = '';",
            "// Artifacts awareness\n"
            "let artifactsLine = 'Available \\u2014 use Artifacts List/Read/Search/Write tools to access project knowledge base (goals, decisions, open questions, assets)';\n\n"
            "// Memories\nlet memoriesSection = '';"
        )
        # Add to sensory field
        code = code.replace(
            "Pending tasks: ${taskLine}\\n${memoriesSection}---",
            "Pending tasks: ${taskLine}\\nArtifacts: ${artifactsLine}\\n${memoriesSection}---"
        )
        # Update version
        code = code.replace("// Majordomo 0.05:", "// Majordomo 0.07:")
        n["parameters"]["jsCode"] = code
        break

# -- 6. Write output --

payload = {
    "name": w["name"],
    "nodes": w["nodes"],
    "connections": w["connections"],
    "settings": w.get("settings", {}),
}

with open(r"E:\AI\majordomo\artifacts\workflow_0.07.json", "w") as f:
    json.dump(payload, f, indent=2)

print(f"Workflow: {payload['name']}")
print(f"Nodes: {len(payload['nodes'])}")
print(f"New tools: {[t['name'] for t in new_tools]}")

agent_tools = 0
for src, conns in payload["connections"].items():
    for otype, outputs in conns.items():
        if otype == "ai_tool":
            for ol in outputs:
                for c in ol:
                    if c.get("node") == "Introspective Agent":
                        agent_tools += 1
print(f"Tools connected to agent: {agent_tools}")
