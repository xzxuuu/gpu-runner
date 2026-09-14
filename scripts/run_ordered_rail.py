#!/usr/bin/env python3
"""Run or audit the resumable ordered-rail CUDA search."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from puzzlegpu.rail_runner import audit, run


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("run", "audit"))
    parser.add_argument("job", type=Path)
    parser.add_argument("receipts", type=Path)
    parser.add_argument("--native", type=Path, default=Path("/usr/local/bin/puzzlegpu-cuda"))
    parser.add_argument("--device", type=int, default=0)
    parser.add_argument("--capacity", type=int, default=8_388_608)
    args = parser.parse_args()
    report = (
        run(args.job, args.receipts, args.native, device=args.device, capacity=args.capacity)
        if args.mode == "run"
        else audit(args.job, args.receipts)
    )
    print(json.dumps(report, sort_keys=True, indent=2))
    if args.mode == "audit" and report["status"] == "incomplete":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
