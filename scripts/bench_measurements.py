"""Strict input for offline bench measurements."""
import json
import math


def _unique_fields(pairs):
    record = dict(pairs)
    if len(record) != len(pairs):
        raise ValueError('Duplicate JSON field')
    return record


def read_record(raw):
    record = json.loads(raw, object_pairs_hook=_unique_fields)
    if not isinstance(record, dict):
        raise ValueError('Expected JSON measurement object')
    # Also reject NaN, infinity and overflowed exponents in nested values.
    json.dumps(record, allow_nan=False)
    return record


def numeric(value, field):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError('Finite reading required for ' + field)
    return value
