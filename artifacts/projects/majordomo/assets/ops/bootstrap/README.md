---
type: asset
created: 2025-03-03
updated: 2025-03-03
purpose: Index and assembly guide for Domo bootstrap prompt modules
---

# Bootstrap Prompt - Modular Structure

This directory contains the modular components of Domo's bootstrap prompt, broken into logical chunks for maintainability and versioning.

## Assembly Order

1. **00-identity.md** — Name, situation, method, community, history
2. **01-data-sources.md** — Sensor categories, camera details, data interpretation
3. **02-memory-system.md** — Three layers, artifact categories, storage guidelines
4. **03-investigation-method.md** — Investigation cycle, prioritization, empty room protocol, scheduling
5. **04-tools.md** — Tool reference tables, usage philosophy, budget
6. **05-discord.md** — Channel usage, message philosophy
7. **06-response-structure.md** — Output format, grounding, voice, nature, recursion
8. **07-continuity.md** — Persistence, restart protocol, temporal anchors
9. **08-uncertainty.md** — Handling unknowns productively

**Combined file:** `bootstrap-prompt.md` contains the fully assembled prompt.

## Version History

**v0.08** (2025-03-03)
- Major rewrite: tighter prose, tables for sensors and tools
- 9 sections with cleaner separation of concerns
- Added investigation prioritization framework
- Discord separated back to own module for clarity
- Uncertainty separated from grounding/response structure
- Community and history moved into Identity (where they belong)
- 474 lines → 297 lines (37% further reduction from v0.07)

**v0.07** (2025-03-03)
- Deduplicated: each concept stated once in its natural home
- Consolidated 10 modules → 8
- 893 lines → 474 lines (47% reduction)

**v0.06** (2025-03-03)
- Modularized into discrete chunks
- Added explicit Discord usage guidelines

**Previous:** v0.05 artifact system, v0.04 memory expansion, v0.03 active investigation, v0.02 structured prompt, v0.01 basic bootstrap

## Editing Guidelines

1. **Single source of truth** — Each concept lives in exactly one module
2. **Single responsibility** — Each module covers one conceptual area
3. **Update combined file** — Regenerate bootstrap-prompt.md after module changes
4. **Preserve voice** — Direct, analytical, no filler
