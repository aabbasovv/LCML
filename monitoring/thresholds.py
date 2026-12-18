def alerts(stats, limits):
    result = []
    if stats.get("critical", 0) > 0:
        result.append("critical")
    if stats.get("requests", 0) >= limits["min_requests"]:
        for key in ("error_rate", "limited_rate", "refund_rate", "p95_ms"):
            value = stats.get(key)
            limit = limits.get(key)
            if value is not None and limit is not None and value > limit:
                result.append(key)
    return result
