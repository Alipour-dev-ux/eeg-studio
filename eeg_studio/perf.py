"""Tiny startup timing helper (shown in Help -> About)."""
import time

_T0 = time.perf_counter()
MARKS: list[tuple[str, float]] = []


def mark(name: str) -> None:
    MARKS.append((name, time.perf_counter() - _T0))


def report() -> str:
    return "\n".join(f"{n}: {t * 1000:.0f} ms" for n, t in MARKS)
