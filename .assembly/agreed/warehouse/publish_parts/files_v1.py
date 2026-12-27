"""Writes the files of the first form.

Moved here from warehouse/publish.py by PUBL-001.
Holds, unchanged: SKIP, LATEST_LIMIT, STATUS_LIMIT, SERIES_LIMIT, GEO_LIMITS, GEO_TOLERANCE, _round, features, geo,
calendar, TABLES_NAME, manifest_json, tables_json, TOPICS_KEY, TOPICS_REVIEW_KEY, TOPICS_GZIP_LIMIT, TOPIC_PERIODS,
topics_json, topics_review, topics, published_v2, main.
"""

from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
