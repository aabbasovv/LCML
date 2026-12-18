import json
import sys
from datetime import datetime, timezone


def emit(
    request_id,
    version,
    status,
    latency_ms,
    steps=0,
    tokens=0,
    limited=False,
    tools=(),
    route="",
    registry_version=None,
):
    sys.stdout.write(
        json.dumps(
            {
                "ts": datetime.now(timezone.utc).isoformat(),
                "request_id": request_id,
                "version": version,
                "registry_version": registry_version,
                "route": route,
                "status": status,
                "latency_ms": latency_ms,
                "steps": steps,
                "tokens": tokens,
                "limited": limited,
                "tools": list(tools),
            }
        )
        + "\n"
    )
    sys.stdout.flush()
