"""Metric series feature: one host's stored metrics over a time window, ready to chart.

catalog.py lists the metrics that can be requested, windows.py holds the pure rules for
bucket sizes, expected samples and reporting gaps, queries.py builds the SQL, service.py runs
it and router.py serves GET /api/v1/metrics/series. The feature is read-only: it never writes,
updates or deletes stored snapshots.
"""
