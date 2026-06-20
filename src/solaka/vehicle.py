"""
Vehicle dynamics model for the WSC solar car.

Computes tractive power demand at any speed and road grade,
accounting for aerodynamic drag, rolling resistance, and gradient forces.
Regenerative braking recaptures a fraction of kinetic energy on descent.
"""

from __future__ import annotations
import math
from . import config as cfg


def aero_force_n(speed_ms: float) -> float:
    """Aerodynamic drag force (N)."""
    return 0.5 * cfg.AIR_DENSITY * cfg.CD * cfg.FRONTAL_AREA_M2 * speed_ms ** 2


def roll_force_n(grade_pct: float) -> float:
    """Rolling resistance force (N) on a graded surface."""
    theta = math.atan(grade_pct / 100.0)
    return cfg.ROLLING_COEFF * cfg.VEHICLE_MASS_KG * cfg.GRAVITY * math.cos(theta)


def grade_force_n(grade_pct: float) -> float:
    """Gravitational component along slope (N). Positive = uphill resistance."""
    theta = math.atan(grade_pct / 100.0)
    return cfg.VEHICLE_MASS_KG * cfg.GRAVITY * math.sin(theta)


def wheel_power_w(speed_kmh: float, grade_pct: float) -> float:
    """
    Net mechanical power (W) required at the wheel.

    Positive → power consumed (driving uphill or flat).
    Negative → power generated (descending, available for regen).
    """
    v = speed_kmh / 3.6  # m/s
    if v < 0.01:
        return 0.0

    Fa = aero_force_n(v)
    Fr = roll_force_n(grade_pct)
    Fg = grade_force_n(grade_pct)

    total_force = Fa + Fr + Fg
    return total_force * v


def motor_electrical_power_w(speed_kmh: float, grade_pct: float) -> float:
    """
    Electrical power (W) drawn from the bus to propel the car at the given
    speed and grade.

    On downhill segments, returns a negative value representing regen power
    delivered back to the bus (at regen efficiency).
    """
    P_wheel = wheel_power_w(speed_kmh, grade_pct)

    if P_wheel >= 0:
        # Driving: electrical input is larger than wheel power
        return P_wheel / (cfg.MOTOR_EFFICIENCY * cfg.DRIVETRAIN_EFF)
    else:
        # Regenerating: electrical output is smaller than wheel power recovered
        REGEN_EFF = 0.70   # combined motor + controller regen efficiency
        return P_wheel * REGEN_EFF


def total_power_demand_w(speed_kmh: float, grade_pct: float) -> float:
    """Total electrical power (W) from bus = motor + auxiliaries."""
    return motor_electrical_power_w(speed_kmh, grade_pct) + cfg.AUX_LOAD_W


def max_speed_flat_kmh(available_power_w: float) -> float:
    """
    Solve for maximum speed (km/h) achievable with given available power on flat ground.
    Uses bisection over [0, 200 km/h].
    """
    def residual(v_kmh: float) -> float:
        return total_power_demand_w(v_kmh, 0.0) - available_power_w

    lo, hi = 0.0, 200.0
    if residual(hi) <= 0:
        return hi
    if residual(lo) >= 0:
        return 0.0

    for _ in range(50):
        mid = (lo + hi) / 2
        if residual(mid) < 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def power_speed_table(grade_pct: float = 0.0) -> list[dict]:
    """Return a table of power vs speed for analysis."""
    rows = []
    for v in range(0, 131, 10):
        P_wheel = wheel_power_w(float(v), grade_pct)
        P_elec  = motor_electrical_power_w(float(v), grade_pct)
        rows.append({
            "speed_kmh":        v,
            "P_wheel_W":        round(P_wheel, 0),
            "P_motor_elec_W":   round(P_elec, 0),
            "P_total_W":        round(P_elec + cfg.AUX_LOAD_W, 0),
        })
    return rows
