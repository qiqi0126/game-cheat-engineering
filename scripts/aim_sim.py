#!/usr/bin/env python3
"""aim_sim.py — aimbot humanization / convergence simulator and tuning harness.

Simulates screen-space target acquisition at a fixed tick rate:
  reaction delay (lognormal) -> exponential smoothing (frame-rate independent)
  -> small per-tick jitter -> stop within stop-px.
It reports time-to-target, overshoot and failure counts so smooth/FOV/reaction values can be
tuned against measurable behavior instead of guesswork.

Examples:
  python aim_sim.py --self-test
  python aim_sim.py --trials 300 --hz 144 --rate 12 --stop-px 2.0 --jitter-px 0.4
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from typing import Dict, List, Optional, Sequence

sys.dont_write_bytecode = True  # keep the skill folder clean when imported as a tuning tool
from cheat_math import clamp, exp_alpha, sample_reaction_ms  # noqa: E402


def simulate_once(rng: random.Random, hz: int, rate: float, stop_px: float, jitter_px: float,
                  reaction_median_ms: float, max_time_s: float = 2.0) -> Dict:
    dt = 1.0 / hz
    # Target starts 40..320 px away at a random angle and drifts slowly (strafe-like).
    start_dist = rng.uniform(40.0, 320.0)
    angle = rng.uniform(0.0, 2.0 * math.pi)
    d0 = (math.cos(angle), math.sin(angle))
    target0 = (d0[0] * start_dist, d0[1] * start_dist)
    drift_speed = rng.uniform(0.0, 90.0)             # px/s
    drift_angle = rng.uniform(0.0, 2.0 * math.pi)
    drift = (math.cos(drift_angle) * drift_speed, math.sin(drift_angle) * drift_speed)

    reaction_ms = sample_reaction_ms(rng, reaction_median_ms)
    reaction_s = reaction_ms / 1000.0
    cross = (0.0, 0.0)
    t = 0.0
    overshoot = 0.0
    max_step = 0.0
    steps = 0
    converged = False
    move_start = None
    # For a target moving at drift_speed, exponential smoothing with gain `rate` has a steady-state
    # tracking lag of drift_speed / rate. "On target" therefore means entering this tracking band
    # (stop_px + lag) and holding it for 3 consecutive ticks, not just an instant hit on a still target.
    track_band = stop_px + drift_speed / rate
    on_target_ticks = 0

    while t < max_time_s:
        target = (target0[0] + drift[0] * t, target0[1] + drift[1] * t)
        if t < reaction_s:
            t += dt
            continue
        if move_start is None:
            move_start = t
        dx, dy = target[0] - cross[0], target[1] - cross[1]
        dist = math.hypot(dx, dy)
        if dist <= track_band:
            on_target_ticks += 1
            if on_target_ticks >= 3:
                converged = True
                break
        else:
            on_target_ticks = 0
        a = exp_alpha(rate, dt)
        step_x, step_y = dx * a, dy * a
        # jitter is perpendicular-ish random; keep it small relative to the remaining distance
        step_x += rng.uniform(-jitter_px, jitter_px) * 0.35
        step_y += rng.uniform(-jitter_px, jitter_px) * 0.35
        max_step = max(max_step, math.hypot(step_x, step_y) / dt)
        cross = (cross[0] + step_x, cross[1] + step_y)
        # Overshoot: component of (cross - target) along the initial approach direction.
        overshoot = max(overshoot, (cross[0] - target[0]) * d0[0] + (cross[1] - target[1]) * d0[1])
        steps += 1
        t += dt

    move_ms = (t - (move_start or t)) * 1000.0
    return {
        "converged": converged,
        "reaction_ms": reaction_ms,
        "move_ms": move_ms,
        "total_ms": reaction_ms + move_ms,
        "overshoot_px": overshoot,
        "steps": steps,
        "max_step_px_per_s": max_step,
    }


def percentile(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = clamp((len(s) - 1) * p, 0, len(s) - 1)
    lo, hi = int(math.floor(k)), int(math.ceil(k))
    if lo == hi:
        return s[lo]
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def run(trials: int, hz: int, rate: float, stop_px: float, jitter_px: float,
        reaction_median_ms: float, seed: int) -> Dict:
    rng = random.Random(seed)
    rows = [simulate_once(rng, hz, rate, stop_px, jitter_px, reaction_median_ms) for _ in range(trials)]
    totals = [r["total_ms"] for r in rows]
    moves = [r["move_ms"] for r in rows]
    reacts = [r["reaction_ms"] for r in rows]
    overs = [r["overshoot_px"] for r in rows]
    fails = sum(1 for r in rows if not r["converged"])
    return {
        "trials": trials,
        "hz": hz,
        "rate_per_sec": rate,
        "stop_px": stop_px,
        "jitter_px": jitter_px,
        "reaction_median_ms": reaction_median_ms,
        "converged": trials - fails,
        "failed": fails,
        "reaction_median_ms_p50": round(percentile(reacts, 0.5), 1),
        "reaction_ms_p95": round(percentile(reacts, 0.95), 1),
        "move_ms_median": round(percentile(moves, 0.5), 1),
        "move_ms_p95": round(percentile(moves, 0.95), 1),
        "total_ms_median": round(percentile(totals, 0.5), 1),
        "total_ms_p95": round(percentile(totals, 0.95), 1),
        "overshoot_px_max": round(max(overs), 2),
        "overshoot_px_p95": round(percentile(overs, 0.95), 2),
        "max_step_px_per_s": round(max(r["max_step_px_per_s"] for r in rows), 1),
    }


def evaluate(report: Dict) -> bool:
    # Sanity gates for a "low-key" human-like profile. Tune thresholds to your own policy.
    return (report["failed"] == 0 and
            report["total_ms_p95"] <= 1500.0 and
            report["overshoot_px_max"] <= 25.0 and
            report["reaction_ms_p95"] <= 450.0)


def main(argv: Optional[Sequence[str]] = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--trials", type=int, default=300)
    ap.add_argument("--hz", type=int, default=144)
    ap.add_argument("--rate", type=float, default=12.0, help="smoothing rate per second (6..24 typical)")
    ap.add_argument("--stop-px", type=float, default=2.0)
    ap.add_argument("--jitter-px", type=float, default=0.4)
    ap.add_argument("--reaction-median-ms", type=float, default=150.0)
    ap.add_argument("--seed", type=int, default=20261227)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    if args.trials < 1 or args.hz < 10 or args.rate <= 0 or args.stop_px <= 0 or args.jitter_px < 0:
        ap.error("invalid simulation parameters")
    report = run(args.trials, args.hz, args.rate, args.stop_px, args.jitter_px, args.reaction_median_ms, args.seed)
    ok = evaluate(report)
    if args.json:
        print(json.dumps({"ok": ok, **report}, ensure_ascii=False, indent=2))
    else:
        for k, v in report.items():
            print(f"{k:24s} {v}")
        print("AIM SIMULATION " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
