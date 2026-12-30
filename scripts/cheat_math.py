#!/usr/bin/env python3
"""cheat_math.py — reference math + self-tests for ESP/aimbot/radar/prediction.

Pure standard library. Import the functions as a reference implementation, or run:
    python cheat_math.py --self-test
"""
from __future__ import annotations

import argparse
import math
import random
import sys
from typing import Iterable, List, Optional, Sequence, Tuple

Vec3 = Tuple[float, float, float]
Vec2 = Tuple[float, float]
Matrix16 = Sequence[float]


def vadd(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def vsub(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def vmul(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def dist3(a: Vec3, b: Vec3) -> float:
    d = vsub(a, b)
    return math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])


def clamp(x: float, lo: float, hi: float) -> float:
    return lo if x < lo else hi if x > hi else x


def transpose16(m: Matrix16) -> Tuple[float, ...]:
    """Transpose a flat 16-float 4x4 matrix (row-major <-> column-major)."""
    if len(m) != 16:
        raise ValueError("matrix must have 16 elements")
    return tuple(m[c * 4 + r] for r in range(4) for c in range(4))


def clip_row_major(m: Matrix16, p: Vec3):
    """UE-style row-major FMatrix * row vector [x,y,z,1]: returns (clip_x, clip_y, clip_z, clip_w)."""
    x, y, z = p
    return (
        x * m[0] + y * m[4] + z * m[8] + m[12],
        x * m[1] + y * m[5] + z * m[9] + m[13],
        x * m[2] + y * m[6] + z * m[10] + m[14],
        x * m[3] + y * m[7] + z * m[11] + m[15],
    )


def project_row_major(m: Matrix16, p: Vec3, sw: int, sh: int) -> Optional[Vec2]:
    """World -> screen pixels. Returns None if behind camera or far outside NDC bounds."""
    cx, cy, cz, cw = clip_row_major(m, p)
    if cw < 0.01:
        return None
    nx, ny = cx / cw, cy / cw
    if nx < -1.2 or nx > 1.2 or ny < -1.2 or ny > 1.2:
        return None
    return (sw * 0.5 * (1.0 + nx), sh * 0.5 * (1.0 - ny))


def project_col_major(m: Matrix16, p: Vec3, sw: int, sh: int) -> Optional[Vec2]:
    """Convenience for engines storing column-major/column-vector matrices (transpose first)."""
    return project_row_major(transpose16(m), p, sw, sh)


def normalize_deg(d: float) -> float:
    while d > 180.0:
        d -= 360.0
    while d < -180.0:
        d += 360.0
    return d


def calc_angles_ue(eye: Vec3, target: Vec3) -> Tuple[float, float]:
    """UE FRotator: X forward, Y right, Z up; pitch up positive, yaw right positive (degrees)."""
    d = vsub(target, eye)
    horiz = math.hypot(d[0], d[1])
    pitch = math.degrees(math.atan2(d[2], horiz))
    yaw = math.degrees(math.atan2(d[1], d[0]))
    return pitch, yaw


def exp_alpha(rate_per_sec: float, dt: float) -> float:
    return 1.0 - math.exp(-rate_per_sec * dt)


def smooth_step(delta: Vec2, rate_per_sec: float, dt: float) -> Vec2:
    a = exp_alpha(rate_per_sec, dt)
    return (delta[0] * a, delta[1] * a)


def predict_aim_point(origin: Vec3, target_pos: Vec3, target_vel: Vec3,
                      projectile_speed: float, gravity: float, latency_sec: float) -> Vec3:
    """Iterative lead + gravity compensation. Z is up; pass gravity<=0 if engine differs."""
    if projectile_speed <= 1.0:
        return target_pos
    t = dist3(origin, target_pos) / projectile_speed + latency_sec
    for _ in range(3):
        p = vadd(target_pos, vmul(target_vel, t))
        t = dist3(origin, p) / projectile_speed + latency_sec
    p = vadd(target_pos, vmul(target_vel, t))
    return (p[0], p[1], p[2] + 0.5 * gravity * t * t)


def project_aabb_row_major(m: Matrix16, center: Vec3, extents: Vec3, sw: int, sh: int
                           ) -> Optional[Tuple[float, float, float, float]]:
    xs: List[float] = []
    ys: List[float] = []
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            for sz in (-1.0, 1.0):
                p = (center[0] + sx * extents[0], center[1] + sy * extents[1], center[2] + sz * extents[2])
                s = project_row_major(m, p, sw, sh)
                if s is None:
                    return None
                xs.append(s[0])
                ys.append(s[1])
    return (min(xs), min(ys), max(xs), max(ys))


def radar_point(delta_x: float, delta_y: float, yaw_deg: float, range_units: float, radius_px: float
                ) -> Tuple[float, float, bool]:
    """2D radar offset from radar center for UE-like axes (X forward, Y right).

    Positive radar Y is down on screen, so forward targets map upward (negative Y).
    Returns (dx_px, dy_px, was_clamped).
    """
    yaw = math.radians(yaw_deg)
    forward = delta_x * math.cos(yaw) + delta_y * math.sin(yaw)
    right = -delta_x * math.sin(yaw) + delta_y * math.cos(yaw)
    if range_units <= 0 or radius_px <= 0:
        return (0.0, 0.0, False)
    scale = radius_px / range_units
    rx, ry = right * scale, -forward * scale
    ln = math.hypot(rx, ry)
    clamped = ln > radius_px
    if clamped and ln > 0:
        rx *= radius_px / ln
        ry *= radius_px / ln
    return (rx, ry, clamped)


def jitter_in_sphere(point: Vec3, radius: float, rng: random.Random) -> Vec3:
    dx, dy, dz = rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0), rng.uniform(-1.0, 1.0)
    ln = math.sqrt(dx * dx + dy * dy + dz * dz)
    if ln < 1e-6 or radius <= 0:
        return point
    r = (rng.random() ** (1.0 / 3.0)) * radius
    return (point[0] + dx / ln * r, point[1] + dy / ln * r, point[2] + dz / ln * r)


def sample_reaction_ms(rng: random.Random, median_ms: float = 150.0, sigma: float = 0.35,
                       lo: float = 60.0, hi: float = 450.0) -> float:
    """Lognormal reaction delay, clamped to a plausible human range."""
    v = rng.lognormvariate(math.log(median_ms), sigma)
    return clamp(v, lo, hi)


IDENTITY = (
    1.0, 0.0, 0.0, 0.0,
    0.0, 1.0, 0.0, 0.0,
    0.0, 0.0, 1.0, 0.0,
    0.0, 0.0, 0.0, 1.0,
)


def translated(tx: float, ty: float, tz: float) -> Tuple[float, ...]:
    m = list(IDENTITY)
    m[12], m[13], m[14] = tx, ty, tz
    return tuple(m)


def self_test() -> int:
    ok = True

    def check(name: str, cond: bool, detail: str = "") -> None:
        nonlocal ok
        print(("PASS " if cond else "FAIL ") + name + ("" if cond else f" ({detail})"))
        ok = ok and cond

    def close(a: float, b: float, eps: float = 1e-4) -> bool:
        return abs(a - b) <= eps

    sw, sh = 1920, 1080
    p = project_row_major(IDENTITY, (0.0, 0.0, 10.0), sw, sh)
    check("identity projects forward point to center", p is not None and close(p[0], 960) and close(p[1], 540), repr(p))

    p = project_row_major(translated(0.5, 0.0, 5.0), (0.0, 0.0, 0.0), sw, sh)
    check("row-vector translation +X shifts right", p is not None and close(p[0], 1440) and close(p[1], 540), repr(p))

    p = project_row_major(translated(0.0, 0.5, 5.0), (0.0, 0.0, 0.0), sw, sh)
    check("row-vector translation +Y (up) shifts screen up", p is not None and close(p[1], 270), repr(p))

    # Identity is orthographic (w == 1), so use a perspective-like matrix where w tracks z for
    # the behind-camera case. This mirrors a real projection matrix more closely.
    persp = list(IDENTITY)
    persp[11] = 1.0  # w' = z
    persp[15] = 0.0
    check("identity projects forward point", project_row_major(IDENTITY, (0.0, 0.0, -1.0), sw, sh) is not None)
    check("behind camera (w<0.01) rejected", project_row_major(tuple(persp), (0.0, 0.0, -1.0), sw, sh) is None)
    check("far off-screen rejected", project_row_major(IDENTITY, (100.0, 0.0, 10.0), sw, sh) is None)

    # Column-major helper: a column-vector matrix is the transpose of the row-vector matrix.
    m = translated(0.10, -0.10, 4.0)
    pt = (0.2, 0.3, 0.0)
    a = project_row_major(m, pt, sw, sh)
    b = project_col_major(transpose16(m), pt, sw, sh)
    check("column-major helper matches transposed input", a is not None and b is not None and close(a[0], b[0]) and close(a[1], b[1]), f"a={a} b={b}")

    check("normalize 370 -> 10", close(normalize_deg(370.0), 10.0))
    check("normalize -190 -> 170", close(normalize_deg(-190.0), 170.0))

    pitch, yaw = calc_angles_ue((0.0, 0.0, 0.0), (10.0, 0.0, 0.0))
    check("+X is yaw 0 pitch 0", close(pitch, 0.0) and close(yaw, 0.0), f"{pitch},{yaw}")
    pitch, yaw = calc_angles_ue((0.0, 0.0, 0.0), (0.0, 10.0, 0.0))
    check("+Y is yaw +90", close(yaw, 90.0), repr(yaw))
    pitch, yaw = calc_angles_ue((0.0, 0.0, 0.0), (0.0, 0.0, 10.0))
    check("+Z is pitch +90", close(pitch, 90.0), repr(pitch))

    # Frame-rate-independent convergence: after 1 second both 60Hz and 144Hz should have moved
    # the same fraction (1 - exp(-k)) of a 100px delta.
    k = 12.0
    for hz in (60, 144):
        rem = 100.0
        dt = 1.0 / hz
        for _ in range(hz):
            rem -= smooth_step((rem, 0.0), k, dt)[0]
        expected = 100.0 * math.exp(-k)
        check(f"smoothed residual after 1s at {hz}Hz", close(rem, expected, 0.05), f"{rem} vs {expected}")

    origin, tp, tv = (0.0, 0.0, 0.0), (1000.0, 0.0, 0.0), (100.0, 0.0, 0.0)
    sp, lat = 500.0, 0.02
    aim = predict_aim_point(origin, tp, tv, sp, 0.0, lat)
    t_expected = (aim[0] - tp[0]) / tv[0] if tv[0] else 0.0
    residual = dist3(origin, aim) / sp + lat - t_expected
    check("prediction lead is self-consistent", abs(residual) < 1e-2 and aim[0] > tp[0] + 100, f"aim={aim}, residual={residual}")

    aim_static = predict_aim_point(origin, (1000.0, 0.0, 0.0), (0.0, 0.0, 0.0), 500.0, 0.0, 0.02)
    check("stationary target gets latency lead", close(aim_static[0], 1000.0), repr(aim_static))
    check("gravity drops aim point (Z up)", predict_aim_point(origin, (100.0, 0.0, 0.0), (0.0, 0.0, 0.0), 100.0, -9.8, 0.0)[2] < -1.0)

    box = project_aabb_row_major(translated(0.0, 0.0, 0.0), (0.0, 0.0, 10.0), (1.0, 1.0, 1.0), sw, sh)
    check("AABB projection bounds", box is not None and box[0] < 960 < box[2] and box[1] < 540 < box[3], repr(box))

    r = radar_point(10.0, 0.0, 0.0, 100.0, 150.0)
    check("radar: target straight ahead is up", close(r[0], 0.0) and r[1] < 0 and not r[2], repr(r))
    r = radar_point(0.0, 50.0, 0.0, 100.0, 150.0)
    check("radar: target right is right", r[0] > 0 and close(r[1], 0.0) and not r[2], repr(r))
    r = radar_point(0.0, 100.0, 90.0, 100.0, 150.0)
    check("radar: yaw rotates forward axis", close(r[0], 0.0, 1e-3) and close(r[1], -150.0, 1e-3), repr(r))
    r = radar_point(1000.0, 0.0, 0.0, 100.0, 150.0)
    check("radar: far point clamps to circle", r[2] and close(math.hypot(r[0], r[1]), 150.0, 1e-3), repr(r))

    rng = random.Random(12345)
    center = (1.0, 2.0, 3.0)
    j = jitter_in_sphere(center, 0.5, rng)
    check("jitter stays within radius", dist3(center, j) <= 0.5 + 1e-9, repr(j))
    delays = [sample_reaction_ms(rng) for _ in range(2000)]
    check("reaction delay stays plausible", all(60.0 <= d <= 450.0 for d in delays) and 100.0 < sorted(delays)[1000] < 220.0,
          f"median={sorted(delays)[1000]:.1f}")

    print("SELF-TEST " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def main(argv: Optional[Sequence[str]] = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--self-test", action="store_true", help="run built-in tests (default)")
    args = ap.parse_args(argv)
    return self_test()


if __name__ == "__main__":
    raise SystemExit(main())
