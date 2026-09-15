#!/usr/bin/env python3
"""Poll, collect, audit, and unconditionally terminate one exact Runpod Pod."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from decimal import ROUND_FLOOR, Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.collect_runpod_result import collect


def budget_seconds(hourly_price: str, ceiling_usd: str) -> int:
    try:
        price = Decimal(hourly_price)
        ceiling = Decimal(ceiling_usd)
    except InvalidOperation as error:
        raise ValueError("price and ceiling must be decimal numbers") from error
    if price <= 0 or ceiling <= 0:
        raise ValueError("price and ceiling must be positive")
    return int((ceiling / price * 3600).to_integral_value(rounding=ROUND_FLOOR))


def terminate_pod(pod_id: str, api_key: str) -> None:
    request = urllib.request.Request(
        f"https://rest.runpod.io/v1/pods/{pod_id}",
        method="DELETE",
        headers={"Authorization": f"Bearer {api_key}", "User-Agent": "puzzlegpu-supervisor/1"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            if not 200 <= response.status < 300:
                raise RuntimeError(f"Runpod termination returned HTTP {response.status}")
    except urllib.error.HTTPError as error:
        if error.code != 404:
            raise


def result_ready(base_url: str) -> bool:
    request = urllib.request.Request(
        base_url.rstrip("/") + "/RESULT",
        headers={"User-Agent": "Mozilla/5.0 (compatible; puzzlegpu-supervisor/1)"},
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.read(32).strip() in {b"COMPLETE", b"ERROR"}
    except urllib.error.HTTPError as error:
        if error.code in {403, 404, 502, 503}:
            return False
        raise
    except urllib.error.URLError:
        return False


def supervise(
    *, pod_id: str, base_url: str, api_key: str, key: Path, job: Path, output: Path,
    max_total_seconds: int, poll_seconds: int,
) -> dict[str, object]:
    deadline = time.monotonic() + max_total_seconds
    try:
        while time.monotonic() < deadline:
            if result_ready(base_url):
                return collect(base_url, key, job, output)
            time.sleep(min(poll_seconds, max(0.0, deadline - time.monotonic())))
        raise TimeoutError(f"Pod {pod_id} exceeded {max_total_seconds} seconds")
    finally:
        terminate_pod(pod_id, api_key)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pod-id", required=True)
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--api-key-env", default="RUNPOD_API_KEY")
    parser.add_argument("--key", type=Path, required=True)
    parser.add_argument("--job", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-total-seconds", type=int)
    parser.add_argument("--hourly-price")
    parser.add_argument("--ceiling-usd")
    parser.add_argument("--poll-seconds", type=int, default=15)
    args = parser.parse_args()
    if args.max_total_seconds is not None and (args.hourly_price or args.ceiling_usd):
        parser.error("use --max-total-seconds or --hourly-price with --ceiling-usd, not both")
    if args.max_total_seconds is None:
        if not args.hourly_price or not args.ceiling_usd:
            parser.error("provide --max-total-seconds or both --hourly-price and --ceiling-usd")
        try:
            args.max_total_seconds = budget_seconds(args.hourly_price, args.ceiling_usd)
        except ValueError as error:
            parser.error(str(error))
    if not 60 <= args.max_total_seconds <= 14400:
        parser.error("--max-total-seconds must be in 60..14400")
    if not 1 <= args.poll_seconds <= 60:
        parser.error("--poll-seconds must be in 1..60")
    api_key = os.environ.get(args.api_key_env)
    if not api_key:
        parser.error(f"{args.api_key_env} is not set")
    report = supervise(
        pod_id=args.pod_id, base_url=args.base_url, api_key=api_key, key=args.key,
        job=args.job, output=args.output, max_total_seconds=args.max_total_seconds,
        poll_seconds=args.poll_seconds,
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
