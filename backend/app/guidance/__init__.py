"""Guided investigation: finding-specific guidance in five stages.

Understand (what happened), Learn (what it means technically), Investigate (read-only
commands to run now), Interpret (what their output could mean) and Resolve (conditional,
risk-labelled actions).

Kept separate from the engine and the lessons:

- the engine decides *what is true* and stays authoritative: guidance never changes a status,
  a measurement or a summary, and is chosen from a stored finding without re-running rules;
- lessons explain *concepts* and own the read-only commands. Guidance refers to lessons,
  commands and terms by id instead of copying their text, so there is one place to correct.
"""
