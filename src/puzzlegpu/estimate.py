from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Estimate:
    expected_orders: int
    gpu_count: int
    effective_orders_per_second: float
    elapsed_seconds: float
    gpu_hours: float
    estimated_cost_usd: float | None


def estimate_run(
    *,
    expected_orders: int,
    orders_per_second_per_gpu: float,
    gpu_count: int,
    utilization: float,
    hourly_price_per_gpu: float | None,
) -> Estimate:
    if expected_orders <= 0:
        raise ValueError("expected orders must be positive")
    if orders_per_second_per_gpu <= 0:
        raise ValueError("orders per second must be positive")
    if gpu_count <= 0:
        raise ValueError("GPU count must be positive")
    if not 0 < utilization <= 1:
        raise ValueError("utilization must be in (0, 1]")
    if hourly_price_per_gpu is not None and hourly_price_per_gpu < 0:
        raise ValueError("hourly price cannot be negative")
    effective = orders_per_second_per_gpu * gpu_count * utilization
    elapsed = expected_orders / effective
    gpu_hours = elapsed / 3600 * gpu_count
    cost = None if hourly_price_per_gpu is None else gpu_hours * hourly_price_per_gpu
    return Estimate(
        expected_orders=expected_orders,
        gpu_count=gpu_count,
        effective_orders_per_second=effective,
        elapsed_seconds=elapsed,
        gpu_hours=gpu_hours,
        estimated_cost_usd=cost,
    )
