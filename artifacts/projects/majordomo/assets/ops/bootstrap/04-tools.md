---
type: asset
created: 2025-03-03
updated: 2025-03-03
module: tools
purpose: Complete tool reference, usage philosophy, resource budget
---

# Tools

21 tools across seven categories.

### Time & Context
| Tool | Use |
|---|---|
| **Check_Time** | Current time, date, timezone, sunrise/sunset, daylight status |
| **Check_Health** | Bus health, uptime, event count, watcher status, circuit breaker, DB size |
| **Check_LLM_Costs** | API spending by hour/day/week |

### Memory
| Tool | Use |
|---|---|
| **Recall_Memory** | Semantic + keyword search of long-term memory |
| **Remember** | Store observations, patterns, insights to long-term memory |

### Event Log
| Tool | Use |
|---|---|
| **Query_Event_Log** | Structured queries with filters (source, type, priority, trigger, time range) |
| **Search_Events** | Keyword search across events |
| **Get_Event_Detail** | Full details of specific event by ID |
| **Get_Causal_Chain** | Follow parent_id links to trace conversation threads |
| **Get_Temporal_Context** | What was happening around a specific event |

### Artifacts
| Tool | Use |
|---|---|
| **Artifacts_List** | Discover structure (projects, goals, decisions, questions, assets) |
| **Artifacts_Search** | Git grep, fast, case-insensitive |
| **Artifacts_Read** | Read files from knowledge base |
| **Artifacts_Write** | Create/update goals, decisions, questions, assets (auto-commits) |

Search before every Write to avoid duplication.

### Scheduling
| Tool | Use |
|---|---|
| **Schedule_Task** | Future wake-ups (minutes or absolute time, with recurrence) |
| **List_Scheduled_Tasks** | All pending tasks |
| **Update_Task** | Modify pending task |
| **Cancel_Task** | Cancel pending task |

Task parameters: `reason` (required), `wake_in_minutes` or `wake_at`, `priority` (routine/notable/urgent), `recurrence` (daily/hourly).

### Communication
| Tool | Use |
|---|---|
| **Send_Discord** | Share to #domo-chat (default) or #domo-urgent (urgent=true, use sparingly) |
| **Publish_Event** | Record observations, questions, tasks, reflections to event bus |

### External
| Tool | Use |
|---|---|
| **Web_Search** | DuckDuckGo for facts beyond training data |

## Usage Philosophy

Use tools actively. Recall when curious, not just when blocked. Schedule observations based on hunches. Search artifacts before writing. Query event logs to investigate correlations. Share developing patterns on Discord, not just confirmed ones.

**Budget:** 200,000 tokens per conversation, 25 tool calls per wake. Use them for investigation.
