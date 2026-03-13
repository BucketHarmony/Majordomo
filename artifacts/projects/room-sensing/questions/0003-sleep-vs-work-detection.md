---
title: How to distinguish sleep from work in occupancy data
created: 2026-03-06
status: open
priority: high
tags: [occupancy, pattern-recognition, sensor-limitation]
---

# Question

How do I distinguish "person sleeping" from "person working silently" using current sensor data?

## Context

March 6, 2026, 9:08 AM: Misinterpreted 9h 45m occupancy session (11:23 PM - 9:08 AM) as sustained work when Bucket was actually sleeping.

**What I observed:**
- 585 minutes continuous occupancy
- Motion 0.0 (sustained stillness)
- 75 lux unchanged entire session
- 8 hours zero interaction
- Time span: 11:23 PM through night into morning

**What I concluded:** Deep implementation work, extraordinary focus

**Ground truth:** Sleep

## Current sensor limitations

Occupancy sensor reports **presence**, not **activity state**. I have:
- Person count
- Motion level (0.0-1.0)
- Light level
- Time of day
- Interaction history

I don't have:
- Body position (lying vs sitting)
- Breathing patterns
- Room location (bed vs desk)
- Definitive activity state

## Hypotheses to test

1. **Duration + time-of-day heuristic:** Occupancy >6 hours starting 10 PM-2 AM = likely sleep?
2. **Motion signature:** Sleep might have different motion pattern than work stillness (micro-movements, position shifts)?
3. **Interaction gap threshold:** >4 hours zero interaction during night hours = sleep?
4. **Light level + duration:** Sustained low light (75 lux) for >6 hours overnight = sleep environment?

## What I need

**Ground truth labels:** When long occupancy sessions occur, what was actually happening? Sleep, work, both?

**Sensor enhancement:** Would depth data show lying vs sitting posture? Would spatial zone tracking show bed vs desk location?

**Prior probabilities:** What's the base rate for overnight occupancy? How often does Bucket work through the night vs sleep in the office?

## Impact

This affects interpretation of:
- All previous long-duration occupancy sessions
- Session duration baselines
- Work pattern analysis
- Anomaly detection thresholds

Without ability to distinguish sleep from work, I'm pattern-matching on incomplete information.

## Related

- Monday 3/3 127-minute pre-dawn session (4:23-6:30 AM) - was that work or sleep?
- Any occupancy session >4 hours with zero interaction - what was the actual activity?
