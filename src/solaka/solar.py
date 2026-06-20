"""
Solar irradiance and panel output model for the WSC route.

Uses a simplified clear-sky model (Iqbal Model C approximation) appropriate
for the outback; the WSC is typically run in October under near-cloudless skies.
A cloud-factor parameter allows sensitivity testing.
"""

from __future__ import annotations
import math
from . import config as cfg


def _declination_deg(day_of_year: int) -> float:
    """Solar declination angle (degrees) for given day of year."""
    return 23.45 * math.sin(math.radians((360 / 365) * (day_of_year - 81)))


def _hour_angle_deg(hour: float) -> float:
    """Hour angle (degrees) from solar noon. 1 hour = 15°."""
    return 15.0 * (hour - 12.0)


def solar_elevation_deg(
    lat_south: float,
    day_of_year: int,
    hour_local: float,
) -> float:
    """
    Solar elevation angle (degrees above horizon).

    lat_south  : latitude in degrees South (positive value)
    hour_local : local solar time as decimal hour (e.g. 13.5 = 13:30)
    """
    lat_rad  = math.radians(-lat_south)          # convert to signed (-ve S)
    dec_rad  = math.radians(_declination_deg(day_of_year))
    ha_rad   = math.radians(_hour_angle_deg(hour_local))

    sin_elev = (
        math.sin(lat_rad) * math.sin(dec_rad)
        + math.cos(lat_rad) * math.cos(dec_rad) * math.cos(ha_rad)
    )
    return math.degrees(math.asin(max(-1.0, min(1.0, sin_elev))))


def sunrise_sunset(lat_south: float, day_of_year: int) -> tuple[float, float]:
    """Return (sunrise_hour, sunset_hour) in local solar time."""
    lat_rad = math.radians(-lat_south)
    dec_rad = math.radians(_declination_deg(day_of_year))

    cos_ha = -math.tan(lat_rad) * math.tan(dec_rad)
    cos_ha = max(-1.0, min(1.0, cos_ha))
    ha_deg = math.degrees(math.acos(cos_ha))

    sunrise = 12.0 - ha_deg / 15.0
    sunset  = 12.0 + ha_deg / 15.0
    return sunrise, sunset


def ghi_w_m2(
    lat_south: float,
    day_of_year: int,
    hour_local: float,
    cloud_factor: float = 1.0,
) -> float:
    """
    Global Horizontal Irradiance (W/m²) using a simplified clear-sky model.

    cloud_factor : 1.0 = clear sky, 0.7 = thin cloud cover.
    """
    elev = solar_elevation_deg(lat_south, day_of_year, hour_local)
    if elev <= 0.0:
        return 0.0

    # Extraterrestrial irradiance (W/m²)
    B   = 360 / 365 * (day_of_year - 1)
    E0  = 1 + 0.033 * math.cos(math.radians(B))
    I0  = 1361 * E0   # W/m² top-of-atmosphere

    # Simple Linke-turbidity clear-sky model
    sin_elev = math.sin(math.radians(elev))
    air_mass  = 1.0 / (sin_elev + 0.50572 * (elev + 6.07995) ** -1.6364)
    air_mass  = min(air_mass, 38.0)

    # Beam irradiance
    tau  = 0.65   # broadband atmospheric transmission (dry outback air)
    Ib   = I0 * sin_elev * (tau ** air_mass)

    # Diffuse component (~15% of beam for clear sky)
    Id   = 0.15 * Ib

    ghi  = (Ib + Id) * cloud_factor
    return max(0.0, ghi)


def panel_power_w(
    lat_south: float,
    day_of_year: int,
    hour_local: float,
    cloud_factor: float = 1.0,
    panel_tilt_factor: float = 0.95,  # tilted array captures slightly less than GHI
) -> float:
    """
    Electrical power (W) delivered by the solar array through the MPPT.

    panel_tilt_factor accounts for horizontal-ish array on a moving vehicle.
    """
    irr = ghi_w_m2(lat_south, day_of_year, hour_local, cloud_factor)
    # Temperature-derated cell efficiency
    eff = cfg.SOLAR_CELL_EFF * (
        1 + cfg.SOLAR_TEMP_COEFF * (cfg.SOLAR_CELL_TEMP_C - 25)
    )
    power = (
        irr
        * cfg.SOLAR_AREA_M2
        * panel_tilt_factor
        * eff
        * cfg.MPPT_EFFICIENCY
    )
    return max(0.0, power)


def daily_solar_energy_wh(
    lat_south: float,
    day_of_year: int,
    start_hour: float = 6.0,
    end_hour: float = 18.0,
    cloud_factor: float = 1.0,
) -> float:
    """Integrate panel output (Wh) over a time window with 15-min resolution."""
    dt = 0.25   # hour
    total = 0.0
    t = start_hour
    while t < end_hour:
        total += panel_power_w(lat_south, day_of_year, t + dt / 2, cloud_factor) * dt
    t += dt
    return total


def solar_day_profile(
    lat_south: float,
    day_of_year: int,
    hours: list[float] | None = None,
    cloud_factor: float = 1.0,
) -> list[tuple[float, float]]:
    """Return [(hour, panel_power_W), ...] for a full day."""
    if hours is None:
        hours = [h * 0.25 for h in range(4 * 24)]
    return [(h, panel_power_w(lat_south, day_of_year, h, cloud_factor)) for h in hours]
