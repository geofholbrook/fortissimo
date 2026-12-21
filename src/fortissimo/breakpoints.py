"""Breakpoint files and linear interpolation."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import numpy as np


def load_breakpoints(path: str | Path) -> tuple[np.ndarray, np.ndarray]:
    breakpoint_path = Path(path)
    if not breakpoint_path.is_file():
        raise FileNotFoundError(f"file not found: {breakpoint_path}")

    times: list[float] = []
    values: list[float] = []
    for line_number, raw_line in enumerate(breakpoint_path.read_text().splitlines(), start=1):
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.replace(",", " ").split()
        if len(parts) != 2:
            raise ValueError(
                f"breakpoint line {line_number} must contain time and value: {breakpoint_path}"
            )
        times.append(float(parts[0]))
        values.append(float(parts[1]))

    if not times:
        raise ValueError(f"breakpoint file is empty: {breakpoint_path}")

    time_array = np.asarray(times, dtype=np.float64)
    value_array = np.asarray(values, dtype=np.float64)
    if np.any(np.diff(time_array) < 0):
        raise ValueError(f"breakpoint times must be non-decreasing: {breakpoint_path}")
    return time_array, value_array


def breakpoint_function(
    times: np.ndarray,
    values: np.ndarray,
) -> Callable[[float], float]:
    def value_at(time: float) -> float:
        return float(np.interp(time, times, values, left=values[0], right=values[-1]))

    return value_at


def constant_function(value: float) -> Callable[[float], float]:
    def value_at(_time: float) -> float:
        return value

    return value_at


def integrate_curve(
    curve: Callable[[float], float],
    duration: float,
    sample_rate: int,
) -> float:
    if duration <= 0:
        return 0.0
    n_steps = max(int(np.ceil(duration * sample_rate)), 1)
    times = np.linspace(0.0, duration, n_steps, endpoint=False)
    values = np.array([curve(float(time)) for time in times], dtype=np.float64)
    if np.any(values <= 0):
        raise ValueError("stretch and pitch factors must be positive")
    return float(np.sum(values) / sample_rate)
