#!/usr/bin/env python3
"""Validate one complete negative native benchmark before computing its rate."""

from __future__ import annotations

import argparse
import json
import math
import sys


def validate(output: str, *, trial: int, expected_orders: int) -> dict[str, object]:
    lines = output.splitlines()
    if len(lines) != 1:
        raise ValueError("expected exactly one native RESULT record")
    fields = lines[0].split("\t")
    if len(fields) != 5 or fields[:2] != ["RESULT", "no_match"]:
        raise ValueError("expected one complete no_match RESULT record")
    try:
        orders, wallets = int(fields[2]), int(fields[3])
        seconds = float(fields[4])
    except ValueError as exc:
        raise ValueError("invalid native RESULT counters or duration") from exc
    if orders != expected_orders or not 0 <= wallets <= orders:
        raise ValueError("native RESULT coverage or wallet count mismatch")
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError("native RESULT duration must be finite and positive")
    return {
        "trial": trial,
        "outcome": "no_match",
        "orders": orders,
        "wallets": wallets,
        "seconds": seconds,
        "orders_per_second": orders / seconds,
        "wallets_per_second": wallets / seconds,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--trial", type=int, required=True)
    parser.add_argument("--expected-orders", type=int, required=True)
    args = parser.parse_args()
    try:
        if args.trial < 1 or args.expected_orders < 1:
            raise ValueError("trial and expected orders must be positive")
        result = validate(sys.stdin.read(), trial=args.trial, expected_orders=args.expected_orders)
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
