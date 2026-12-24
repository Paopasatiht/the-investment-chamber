"""Local summary for classroom runs. No content is exported."""

from collections import Counter


def turn_counts(log):
    return dict(Counter(event["role"] for event in log))
