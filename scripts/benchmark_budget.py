"""Evaluate one complete paired benchmark set; this alone is not a release gate."""

import math
import statistics

LIMIT = 2.00
MAX_NOISE = 0.15
PAIRS = 10
METRICS = ("wall_seconds", "peak_rss_bytes")
ENGINES = ("zig", "blood")


class InvalidSample(ValueError):
    pass


def evaluate(samples):
    """Return medians and MADs, refusing to omit or repair invalid samples.

    A sample is a pair in execution order. Each engine's measurement includes
    success and parity booleans, wall_seconds, and peak_rss_bytes. Parity must
    be checked outside the timer against the other engine and a clean rebuild.
    The caller is responsible for establishing provenance and those checks.
    """
    if not isinstance(samples, list) or len(samples) != PAIRS:
        raise InvalidSample("expected exactly ten pairs")
    ratios = {metric: [] for metric in METRICS}
    for index, pair in enumerate(samples):
        if not isinstance(pair, list) or len(pair) != 2:
            raise InvalidSample(f"pair {index + 1}: expected two measurements")
        order = ENGINES if index % 2 == 0 else ENGINES[::-1]
        values = {}
        for measurement, engine in zip(pair, order):
            if not isinstance(measurement, dict) or measurement.get("engine") != engine:
                raise InvalidSample(f"pair {index + 1}: incorrect engine order")
            if measurement.get("success") is not True or measurement.get("parity") is not True:
                raise InvalidSample(f"pair {index + 1}: unsuccessful or non-parity run")
            values[engine] = {}
            for metric in METRICS:
                value = measurement.get(metric)
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0:
                    raise InvalidSample(f"pair {index + 1}: invalid {metric}")
                if metric == "peak_rss_bytes" and (not isinstance(value, int)):
                    raise InvalidSample(f"pair {index + 1}: RSS must be whole bytes")
                if metric == "wall_seconds" and value > 120:
                    raise InvalidSample(f"pair {index + 1}: timeout")
                values[engine][metric] = value
        for metric in METRICS:
            ratio = values["blood"][metric] / values["zig"][metric]
            if not math.isfinite(ratio) or ratio <= 0:
                raise InvalidSample(f"pair {index + 1}: invalid {metric} ratio")
            ratios[metric].append(ratio)
    results = {}
    for metric, observations in ratios.items():
        median = statistics.median(observations)
        mad = statistics.median(abs(x - median) for x in observations)
        results[metric] = {"ratios": observations, "median": median, "mad": mad,
                           "relative_mad": mad / median}
    # An exceeded ceiling is a failure even when the same set is noisy.
    verdict = ("fail" if any(r["median"] > LIMIT for r in results.values()) else
               "inconclusive" if any(r["relative_mad"] > MAX_NOISE for r in results.values()) else
               "pass")
    return {"verdict": verdict, "metrics": results}


def evaluate_attempts(attempts, retry_reason=None):
    """Evaluate a set and, only if noisy, one complete replacement set.

    Retain both returned results for the archive. Provenance, evidence and
    platform completeness must be checked separately before release.
    """
    if not isinstance(attempts, list) or not 1 <= len(attempts) <= 2:
        raise InvalidSample("expected one set and at most one retry")
    results = [evaluate(attempts[0])]
    if len(attempts) == 2:
        if results[0]["verdict"] != "inconclusive":
            raise InvalidSample("retry allowed only after an inconclusive set")
        if not isinstance(retry_reason, str) or not retry_reason.strip():
            raise InvalidSample("retry requires a load investigation reason")
        results.append(evaluate(attempts[1]))
    return {"verdict": results[-1]["verdict"], "sets": results,
            "retry_reason": retry_reason if len(results) == 2 else None}
