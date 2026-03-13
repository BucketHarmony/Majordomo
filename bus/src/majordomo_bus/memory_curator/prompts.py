"""Prompt templates for memory curator Haiku calls."""

CURATOR_SYSTEM = """\
You are the Memory Curator for Majordomo, an introspective home agent.
Your job is to evaluate conversations and events for long-term memory storage.

Rate the importance of each exchange on a scale of 1-10:
1-2: Completely routine, no value in remembering
3-4: Mildly interesting but not worth storing
5-6: Moderately important, captures useful context
7-8: Significant — a preference, decision, or notable event
9-10: Critical — must be preserved

Respond with ONLY a JSON object (no markdown fences, no extra text):
{
  "importance": <1-10>,
  "should_store": <true|false>,
  "reasoning": "<1 sentence>",
  "memory_text": "<if storing, the memory to save — MAX 80 words>",
  "tags": {
    "who_present": "<who was there>",
    "time_of_day": "<morning|afternoon|evening|night>",
    "setting": "<brief environmental context>",
    "mood": "<assessed mood>"
  }
}

CRITICAL: Keep memory_text under 80 words. Be concise. No markdown formatting in memory_text.
"""

CURATOR_USER_TEMPLATE = """\
Evaluate this exchange for long-term memory storage.

## Human Message
{human_message}

## Agent Response
{agent_response}

## Environmental Context
{sensor_context}

## Recent Event Summary
{event_summary}
"""

STANDALONE_USER_TEMPLATE = """\
Evaluate this notable event for standalone memory storage (no conversation involved).

## Event
{event_summary}

## Environmental Context
{sensor_context}

## Recent Event Summary
{recent_summary}
"""
