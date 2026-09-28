import json
from time import time


def metric(service: str, **values: int | float) -> None:
    print(json.dumps({
        "_aws": {"Timestamp": int(time() * 1000), "CloudWatchMetrics": [{
            "Namespace": "PeakClip", "Dimensions": [["Service"]],
            "Metrics": [{"Name": name, "Unit": "Milliseconds" if name.endswith("Ms") else "Count"}
                        for name in values],
        }]},
        "Service": service,
        **values,
    }, separators=(",", ":")))


def log(event: str, **context: object) -> None:
    print(json.dumps({"event": event, **context}, separators=(",", ":")))
