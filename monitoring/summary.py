from math import ceil


def summarize(rows):
    if not rows:
        raise ValueError("No observations")
    total = len(rows)
    errors = sum(1 for r in rows if 500 <= r["status"] <= 599)
    invalid = sum(1 for r in rows if 400 <= r["status"] <= 499)
    success = [r for r in rows if 200 <= r["status"] <= 299]
    success_count = len(success)
    limited_count = sum(1 for r in success if r["limited"])
    refund_count = sum(1 for r in rows if "create_refund" in r["tools"])
    tokens_sum = sum(r["tokens"] for r in rows)
    avg_steps = sum(r["steps"] for r in rows) / total

    p95_ms = None
    if success_count > 0:
        sorted_latencies = sorted(r["latency_ms"] for r in success)
        rank = ceil(0.95 * success_count)
        p95_ms = sorted_latencies[rank - 1]

    return {
        "requests": total,
        "successful": success_count,
        "limited": limited_count,
        "refund_calls": refund_count,
        "errors": errors,
        "error_rate": errors / total,
        "invalid": invalid,
        "limited_rate": limited_count / success_count if success_count else 0,
        "refund_rate": refund_count / total,
        "p95_ms": p95_ms,
        "tokens": tokens_sum,
        "avg_steps": avg_steps,
    }
