"""
Core energy management and speed-strategy optimiser.

Strategy: "Solar-tracking constant-SoC" approach.
  At each route segment the car targets a speed where:
      P_motor(v) + P_aux  =  P_solar(t, lat) + P_battery_discharge

  Speed is varied to keep SoC in the window [SOC_MIN, SOC_MAX].
  When excess solar is available and SoC is at ceiling, speed is increased.
  When SoC falls near the floor, speed is reduced to the minimum.

Motor power cap (1 kW rated) is enforced as a hard limit.
"""

from __future__ import annotations
import math
from dataclasses import dataclass, field

from . import config as cfg
from .battery import BatteryState
from .route import RouteSegment
from .solar import panel_power_w
from .vehicle import total_power_demand_w, max_speed_flat_kmh


@dataclass
class SegmentResult:
    """Output for a single simulated route segment."""
    day:              int
    segment_idx:      int
    dist_start_km:    float
    dist_end_km:      float
    hour_of_day:      float        # solar time at segment midpoint
    speed_kmh:        float
    travel_time_h:    float
    grade_pct:        float
    P_motor_W:        float        # motor electrical power
    P_solar_W:        float        # solar panel power
    P_net_W:          float        # net to/from battery (+ = charging)
    soc_start:        float
    soc_end:          float
    lat_south:        float
    elev_m:           float


@dataclass
class DayResult:
    """Aggregated results for one race day."""
    day:               int
    segments:          list[SegmentResult] = field(default_factory=list)
    dist_start_km:     float = 0.0
    dist_end_km:       float = 0.0
    energy_solar_wh:   float = 0.0
    energy_motor_wh:   float = 0.0
    energy_regen_wh:   float = 0.0
    energy_charged_wh: float = 0.0  # overnight / pre-race charge
    soc_start:         float = cfg.SOC_INITIAL
    soc_end:           float = cfg.SOC_INITIAL
    avg_speed_kmh:     float = 0.0
    total_time_h:      float = 0.0
    distance_km:       float = 0.0


def _optimal_speed(
    solar_w: float,
    battery: BatteryState,
    grade_pct: float,
    elapsed_race_h: float = 0.0,
    total_race_h: float = 27.0,
) -> float:
    """
    Determine target speed (km/h) using a SoC-tracking proportional strategy.

    The race is 27 h of driving spread across 3 days.  We plan a linear SoC
    drawdown from 95 % at t=0 to 20 % at t=27 h.  A proportional controller
    drives more battery when actual SoC is ahead of the plan and conserves
    energy when behind.

    Hard physical limit: motor rated power cap is always enforced.
    """
    # Physical ceiling: motor rated power limits top speed
    motor_max_speed = _grade_adjusted_speed(
        max_speed_flat_kmh(cfg.MOTOR_RATED_W), grade_pct, cfg.MOTOR_RATED_W
    )

    # ── SoC trajectory target ─────────────────────────────────────────────────
    SOC_START   = cfg.SOC_INITIAL          # 0.95
    SOC_END     = cfg.SOC_MIN + 0.05       # 0.20 – a small margin above floor
    t_frac      = min(1.0, elapsed_race_h / total_race_h)
    soc_target  = SOC_START - (SOC_START - SOC_END) * t_frac

    soc_error   = battery.soc - soc_target  # + → ahead of plan (discharge more)

    # ── Proportional battery contribution ────────────────────────────────────
    # Gain: 2000 W per unit SoC error  (±10% error → ±200 W)
    GAIN = 3000.0
    batt_contribution_w = soc_error * GAIN

    # Clamp: never charge intentionally during driving (solar handles that),
    # and never exceed motor cap from battery alone.
    batt_contribution_w = max(-100.0, min(batt_contribution_w, cfg.MOTOR_RATED_W))

    total_available_w = min(
        max(solar_w + batt_contribution_w, cfg.MIN_SPEED_KMH * 0.1),
        cfg.MOTOR_RATED_W,           # hard cap: motor cannot exceed rated power
    )

    # Solve speed that consumes total_available_w at this grade
    if grade_pct != 0.0:
        speed = _grade_adjusted_speed(
            max_speed_flat_kmh(total_available_w), grade_pct, total_available_w
        )
    else:
        speed = max_speed_flat_kmh(total_available_w)

    # Enforce physical and safety bounds
    speed = max(cfg.MIN_SPEED_KMH, min(speed, motor_max_speed))
    return speed


def _grade_adjusted_speed(
    flat_speed_kmh: float,
    grade_pct: float,
    available_w: float,
) -> float:
    """Binary search for speed at the given grade that uses available_w."""
    lo, hi = cfg.MIN_SPEED_KMH, cfg.MAX_SPEED_KMH

    def residual(v: float) -> float:
        return total_power_demand_w(v, grade_pct) - available_w

    if residual(lo) > 0:
        return lo
    if residual(hi) <= 0:
        return hi

    for _ in range(40):
        mid = (lo + hi) / 2
        if residual(mid) < 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def simulate_day(
    day: int,
    segments: list[RouteSegment],
    battery: BatteryState,
    day_of_year: int,
    start_km: float,
    cloud_factor: float = 1.0,
    elapsed_race_h_at_start: float = 0.0,
) -> DayResult:
    """
    Simulate one race day (08:00–17:00 driving) over the given route segments.

    overnight_charge_h : hours of clear-sky charging the night before / dawn.
    Returns a DayResult and mutates battery to its end-of-day state.
    """
    result = DayResult(day=day, dist_start_km=start_km, soc_start=battery.soc)

    # ── Pre-race morning solar charge (06:00 – 08:00) ────────────────────────
    # Use latitude of current position for the charge calculation
    lat_now = segments[0].lat_south_deg if segments else 20.0
    for h in [6.0, 6.5, 7.0, 7.5]:   # 4 × 30-min windows before race start
        P_solar = panel_power_w(lat_now, day_of_year, h + 0.25, cloud_factor)
        dt_s = 1800.0   # 30 min
        delta_wh = battery.update(P_solar, dt_s) * dt_s / 3600.0
        result.energy_charged_wh += P_solar * dt_s / 3600.0

    # ── Drive 08:00 – 17:00 ───────────────────────────────────────────────────
    elapsed_h = 0.0
    race_duration_h = float(cfg.RACE_END_HOUR - cfg.RACE_START_HOUR)

    for i, seg in enumerate(segments):
        if elapsed_h >= race_duration_h:
            break

        hour_now = cfg.RACE_START_HOUR + elapsed_h
        P_solar  = panel_power_w(seg.lat_south_deg, day_of_year, hour_now, cloud_factor)

        # SoC-tracking optimal speed – no pace-forcing, physics-honest.
        elapsed_race_h = elapsed_race_h_at_start + elapsed_h
        speed_kmh = _optimal_speed(
            P_solar, battery, seg.grade_pct,
            elapsed_race_h=elapsed_race_h,
            total_race_h=float(cfg.RACE_DAYS * (cfg.RACE_END_HOUR - cfg.RACE_START_HOUR)),
        )

        travel_time_h = seg.length_km / speed_kmh
        dt_s          = travel_time_h * 3600.0

        # Intended motor power
        P_motor_intended = total_power_demand_w(speed_kmh, seg.grade_pct)
        P_net_intended   = P_solar - P_motor_intended   # + = charging, - = discharging

        # Apply to battery; returns ACTUAL net power after SoC clipping
        soc_before  = battery.soc
        actual_batt = battery.update(P_net_intended, dt_s)
        soc_after   = battery.soc

        # Actual motor power = what solar + battery actually delivered
        P_motor_actual = P_solar - actual_batt
        P_motor_actual = max(0.0, P_motor_actual)   # can't be negative (motor, not regen here)

        elapsed_h += travel_time_h

        result.segments.append(SegmentResult(
            day           = day,
            segment_idx   = i,
            dist_start_km = seg.dist_start_km,
            dist_end_km   = seg.dist_end_km,
            hour_of_day   = hour_now,
            speed_kmh     = round(speed_kmh, 1),
            travel_time_h = travel_time_h,
            grade_pct     = seg.grade_pct,
            P_motor_W     = round(P_motor_actual, 1),
            P_solar_W     = round(P_solar, 1),
            P_net_W       = round(actual_batt, 1),     # actual battery net power
            soc_start     = soc_before,
            soc_end       = soc_after,
            lat_south     = seg.lat_south_deg,
            elev_m        = seg.elev_start_m,
        ))

        # Track actual energy flows
        if P_motor_actual < 0:
            result.energy_regen_wh += abs(P_motor_actual) * travel_time_h
        else:
            result.energy_motor_wh += P_motor_actual * travel_time_h

        result.energy_solar_wh += P_solar * travel_time_h

    # ── Post-race evening solar charge (17:00 – ~19:00) ──────────────────────
    lat_now = segments[min(len(result.segments) - 1, len(segments) - 1)].lat_south_deg \
              if result.segments else 25.0
    for h in [17.0, 17.5, 18.0, 18.5]:
        P_solar = panel_power_w(lat_now, day_of_year, h + 0.25, cloud_factor)
        dt_s    = 1800.0
        battery.update(P_solar, dt_s)
        result.energy_charged_wh += P_solar * dt_s / 3600.0

    # ── Finalise result ───────────────────────────────────────────────────────
    result.soc_end     = battery.soc
    result.total_time_h = elapsed_h
    result.distance_km = (
        result.segments[-1].dist_end_km - start_km if result.segments else 0.0
    )
    result.dist_end_km = result.segments[-1].dist_end_km if result.segments else start_km
    result.avg_speed_kmh = (
        result.distance_km / elapsed_h if elapsed_h > 0 else 0.0
    )
    return result
