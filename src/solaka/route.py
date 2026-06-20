"""
Route model for the WSC Stuart Highway corridor: Darwin → Adelaide.

Elevation waypoints are sourced from published topographic data for
the Stuart Highway (approximate to ±20 m).  Scipy cubic-spline
interpolation produces a smooth profile between waypoints.
"""

from __future__ import annotations

import math
import numpy as np
from scipy.interpolate import CubicSpline
from dataclasses import dataclass
from typing import Tuple

# ── Waypoint Table ────────────────────────────────────────────────────────────
# (cumulative_distance_km, elevation_m, location_name, latitude_deg_south)
_WAYPOINTS = [
    (0,    30,  "Darwin",                  12.46),
    (25,   55,  "Humpty Doo",              12.57),
    (70,   90,  "Noonamah",                12.97),
    (114,  80,  "Adelaide River",          13.24),
    (140,  95,  "Hayes Creek",             13.57),
    (228, 150,  "Pine Creek",              13.83),
    (280, 155,  "Katherine Gorge Jct",     14.25),
    (317, 108,  "Katherine",               14.47),
    (380, 125,  "Larrimah",                15.57),
    (420, 140,  "Mataranka",               14.93),
    (520, 185,  "Daly Waters Jct",         16.26),
    (590, 225,  "Daly Waters",             16.27),
    (650, 258,  "Newcastle Waters",        17.42),
    (713, 265,  "Elliott",                 17.55),
    (800, 292,  "Renner Springs",          18.33),
    (880, 340,  "Three Ways",              19.55),
    (988, 380,  "Tennant Creek",           19.65),
    (1065,320,  "Wauchope",                20.63),
    (1123,560,  "Barrow Creek",            21.54),
    (1209,530,  "Ti Tree",                 22.13),
    (1290,545,  "Aileron",                 22.66),
    (1350,550,  "Ryan Well",               23.17),
    (1420,575,  "Tropic of Capricorn",     23.44),
    (1496,545,  "Alice Springs",           23.70),
    (1560,500,  "Heavitree Gap South",     24.10),
    (1611,465,  "Erldunda",                25.23),
    (1674,300,  "Kulgera (SA border)",     26.00),
    (1700,275,  "Marla approach",          26.27),
    (1837,362,  "Marla",                   27.31),
    (1900,318,  "Cadney Homestead",        27.91),
    (1969,220,  "Coober Pedy",             29.01),
    (2050,188,  "Glendambo approach",      29.85),
    (2131,155,  "Glendambo",               30.96),
    (2200,105,  "Woomera area",            31.50),
    (2260, 80,  "Port Augusta approach",   32.30),
    (2357, 20,  "Port Augusta",            32.49),
    (2400, 12,  "Port Augusta outskirts",  32.70),
    (2503,  6,  "Port Wakefield",          34.18),
    (2600, 55,  "Mallala",                 34.45),
    (2700, 95,  "Gawler",                  34.60),
    (2800, 65,  "Elizabeth",               34.72),
    (2900, 55,  "Para Hills",              34.84),
    (3022, 50,  "Adelaide",                34.93),
]

_dist_km  = np.array([w[0] for w in _WAYPOINTS], dtype=float)
_elev_m   = np.array([w[1] for w in _WAYPOINTS], dtype=float)
_lat_s    = np.array([w[3] for w in _WAYPOINTS], dtype=float)  # °S positive
_names    = [w[2] for w in _WAYPOINTS]

# Build interpolators (natural boundary conditions)
_elev_spline = CubicSpline(_dist_km, _elev_m,  bc_type="not-a-knot")
_lat_spline  = CubicSpline(_dist_km, _lat_s,   bc_type="not-a-knot")


@dataclass
class RouteSegment:
    dist_start_km: float
    dist_end_km:   float
    length_km:     float
    elev_start_m:  float
    elev_end_m:    float
    grade_pct:     float          # positive = uphill
    lat_south_deg: float          # latitude (°S) at segment midpoint


def get_elevation(dist_km: float) -> float:
    """Elevation (m) at distance from Darwin."""
    dist_km = float(np.clip(dist_km, 0, _dist_km[-1]))
    return float(_elev_spline(dist_km))


def get_latitude(dist_km: float) -> float:
    """Latitude in degrees South at distance from Darwin."""
    dist_km = float(np.clip(dist_km, 0, _dist_km[-1]))
    return float(_lat_spline(dist_km))


def build_segments(step_km: float = 1.0) -> list[RouteSegment]:
    """Return a list of RouteSegment objects covering the full route."""
    distances = np.arange(0.0, 3022.0, step_km)
    segments: list[RouteSegment] = []

    for d_start in distances:
        d_end  = min(d_start + step_km, 3022.0)
        length = d_end - d_start
        if length < 1e-6:
            continue

        e_start = get_elevation(d_start)
        e_end   = get_elevation(d_end)
        grade   = (e_end - e_start) / (length * 1000) * 100  # %

        mid     = (d_start + d_end) / 2
        lat     = get_latitude(mid)

        segments.append(RouteSegment(
            dist_start_km=d_start,
            dist_end_km=d_end,
            length_km=length,
            elev_start_m=e_start,
            elev_end_m=e_end,
            grade_pct=grade,
            lat_south_deg=lat,
        ))

    return segments


def route_summary() -> dict:
    """High-level statistics about the route."""
    segs = build_segments(1.0)
    total_ascent  = sum(max(0, s.elev_end_m - s.elev_start_m) for s in segs)
    total_descent = sum(max(0, s.elev_start_m - s.elev_end_m) for s in segs)
    max_grade     = max(abs(s.grade_pct) for s in segs)
    return {
        "total_distance_km": 3022,
        "start_elevation_m": get_elevation(0),
        "end_elevation_m":   get_elevation(3022),
        "max_elevation_m":   float(np.max(_elev_spline(np.linspace(0, 3022, 5000)))),
        "total_ascent_m":    round(total_ascent),
        "total_descent_m":   round(total_descent),
        "max_grade_pct":     round(max_grade, 2),
        "num_segments":      len(segs),
    }
