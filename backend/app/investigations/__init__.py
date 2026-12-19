"""Investigations feature: deterministic, history-based analysis of one host's metrics.

evidence.py turns stored snapshots into an EvidenceBundle, rules/ evaluate it, engine.py runs
the rules, service.py stores results and router.py serves them. Only service.py and router.py
touch the database; evidence building and rules are pure and testable without one.
"""
