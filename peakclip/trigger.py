import argparse
import json
import os
from urllib.request import Request, urlopen

from .clock import identifier


def main() -> None:
    parser = argparse.ArgumentParser(description="Trigger an authorized PeakClip simulator spike")
    parser.add_argument("--stream", default="arena-finals")
    parser.add_argument("--base", default="http://127.0.0.1:8000/api")
    parser.add_argument("--multiplier", type=float, default=5)
    parser.add_argument("--seconds", type=int, default=9)
    args = parser.parse_args()
    token = os.environ.get("PEAKCLIP_ADMIN_TOKEN", "local-demo")
    stream = identifier(args.stream)
    request = Request(f"{args.base.rstrip('/')}/streams/{stream}/simulate",
                      json.dumps({"multiplier": args.multiplier, "seconds": args.seconds}).encode(),
                      headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urlopen(request, timeout=8) as response:
        print(response.read().decode())


if __name__ == "__main__":
    main()
