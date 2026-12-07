"""Shared timing output for standalone verification benchmarks."""
import json
from statistics import median


def median_ms(seconds):
    return 1000 * median(seconds)


def emit_json_line(row):
    print(json.dumps(row), flush=True)
