"""Metric series feature: one host's stored metrics over a time window, ready to chart.

catalog.py lists the metrics that can be requested and windows.py holds the pure rules for
bucket sizes, expected samples and reporting gaps. The feature is read-only: it never writes,
updates or deletes stored snapshots.
"""
