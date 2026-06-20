"""
Full WSC race simulation: 3 days, Darwin → Adelaide.

Runs the energy model day-by-day, accumulates results, and exposes
a clean API for the analysis scripts and notebooks.
"""

from __future__ import annotations
from dataclasses import dataclass, field

from . import config as cfg
from .battery import BatteryState, pack_info
from .route import build_segments, route_summary
from .solar import sunrise_sunset
from .energy_model import DayResult, simulate_day, SegmentResult

# October day-of-year midpoint (WSC typically runs ~14-18 Oct)
_WSC_DOY = 288   # ~15 October


@dataclass
class RaceResult:
    """Top-level container for the complete 3-day simulation."""
    days:           list[DayResult] = field(default_factory=list)
    finished:       bool = False
    finish_km:      float = 0.0
    total_dist_km:  float = 0.0
    avg_speed_kmh:  float = 0.0
    deficit_km:     float = 0.0   # shortfall vs 3022 km (0 if finished)


def run(
    cloud_factor: float = 1.0,
    step_km: float = cfg.SIM_STEP_KM,
    day_of_year: int = _WSC_DOY,
) -> RaceResult:
    """
    Simulate the full WSC race.

    cloud_factor : 1.0 = perfect clear-sky, 0.7 = light cloud cover.
    Returns a RaceResult with per-day and per-segment breakdowns.
    """
    all_segments = build_segments(step_km)
    battery      = BatteryState()

    result = RaceResult()
    cursor = 0   # segment index pointer
    pos_km = 0.0

    for day in range(1, cfg.RACE_DAYS + 1):
        remaining_segments = all_segments[cursor:]
        if not remaining_segments:
            result.finished = True
            break

        elapsed_race_h_so_far = (day - 1) * float(cfg.RACE_END_HOUR - cfg.RACE_START_HOUR)
        day_result = simulate_day(
            day                       = day,
            segments                  = remaining_segments,
            battery                   = battery,
            day_of_year               = day_of_year + (day - 1),
            start_km                  = pos_km,
            cloud_factor              = cloud_factor,
            elapsed_race_h_at_start   = elapsed_race_h_so_far,
        )

        result.days.append(day_result)

        # Advance cursor to the next un-driven segment
        n_driven = len(day_result.segments)
        cursor  += n_driven
        pos_km   = day_result.dist_end_km

        if pos_km >= cfg.TOTAL_DISTANCE_KM:
            result.finished = True
            break

    result.finish_km     = pos_km
    result.total_dist_km = pos_km
    result.deficit_km    = max(0.0, cfg.TOTAL_DISTANCE_KM - pos_km)
    result.finished      = pos_km >= cfg.TOTAL_DISTANCE_KM

    total_h = sum(d.total_time_h for d in result.days)
    if total_h > 0:
        result.avg_speed_kmh = result.total_dist_km / total_h

    return result


def print_summary(r: RaceResult):
    """Print a human-readable race summary to stdout."""
    print("=" * 60)
    print("  WSC ENERGY MODEL — RACE SIMULATION SUMMARY")
    print("=" * 60)

    pi = pack_info()
    print(f"\n  Battery pack : {pi['topology']}  "
          f"{pi['pack_voltage_nominal_V']} V  "
          f"{pi['pack_capacity_Ah']} Ah  "
          f"{pi['pack_energy_kWh']} kWh")
    print(f"  Cells used   : {pi['n_cells_used']} / {pi['n_cells_total']} ({pi['mass_kg']} kg)")
    print(f"  Solar peak   : {cfg.SOLAR_PEAK_W:.0f} W  "
          f"({cfg.SOLAR_AREA_M2} m²  @ {cfg.SOLAR_CELL_EFF*100:.1f}% η)")
    print(f"  Motor        : {cfg.MOTOR_RATED_W/1000:.1f} kW rated  "
          f"| Vehicle {cfg.VEHICLE_MASS_KG} kg\n")

    for d in r.days:
        sr, ss = sunrise_sunset(d.segments[0].lat_south if d.segments else 20.0, _WSC_DOY + d.day - 1)
        print(f"  ── Day {d.day} ──────────────────────────────────────")
        print(f"     Route       : {d.dist_start_km:.0f} km → {d.dist_end_km:.0f} km  "
              f"({d.distance_km:.0f} km covered)")
        print(f"     Avg speed   : {d.avg_speed_kmh:.1f} km/h  "
              f"(driving time {d.total_time_h:.2f} h)")
        print(f"     SoC         : {d.soc_start*100:.1f}% → {d.soc_end*100:.1f}%")
        print(f"     Solar in    : {d.energy_solar_wh:.0f} Wh  "
              f"(+{d.energy_charged_wh:.0f} Wh parked)")
        print(f"     Motor out   : {d.energy_motor_wh:.0f} Wh  "
              f"| Regen : {d.energy_regen_wh:.0f} Wh")
        print(f"     Sunrise/set : {sr:.2f}h / {ss:.2f}h local\n")

    print(f"  ── TOTAL ─────────────────────────────────────────")
    print(f"     Distance    : {r.total_dist_km:.0f} / {cfg.TOTAL_DISTANCE_KM} km  "
          f"({'FINISHED ✓' if r.finished else f'SHORT by {r.deficit_km:.0f} km ✗'})")
    print(f"     Avg speed   : {r.avg_speed_kmh:.1f} km/h  "
          f"(target {cfg.TOTAL_DISTANCE_KM / (cfg.RACE_DAYS * (cfg.RACE_END_HOUR - cfg.RACE_START_HOUR)):.1f} km/h)")
    print("=" * 60)


def get_all_segments(r: RaceResult) -> list[SegmentResult]:
    """Flatten all per-segment results from all days."""
    out = []
    for d in r.days:
        out.extend(d.segments)
    return out
