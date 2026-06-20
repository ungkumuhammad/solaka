"""
Central configuration for the WSC Challenger-class solar car model.
All values here reflect the user-specified constraints or WSC 2023 rules.
"""

import math

# ── Race Rules ────────────────────────────────────────────────────────────────
RACE_START_HOUR   = 8          # 08:00 local time
RACE_END_HOUR     = 17         # 17:00 local time
RACE_DAYS         = 3
TOTAL_DISTANCE_KM = 3022.0     # Darwin → Adelaide (Stuart Highway)
RACE_MONTH        = 10         # October (Southern Hemisphere spring)

# ── Battery Pack ──────────────────────────────────────────────────────────────
CELL_MASS_G          = 45.0    # grams per cell
CELL_VOLTAGE_V       = 3.7     # nominal voltage (Li-ion)
CELL_CAPACITY_AH     = 3.4     # amp-hours per cell
BATTERY_TOTAL_MASS_G = 20_000  # 20 kg total

# Derived: how many cells fit?
N_CELLS = int(BATTERY_TOTAL_MASS_G / CELL_MASS_G)   # 444

# Pack topology – choose series count to target ~48 V bus
N_SERIES   = 13                          # 13S → 48.1 V nominal
N_PARALLEL = N_CELLS // N_SERIES         # 34 parallel strings
N_CELLS_USED = N_SERIES * N_PARALLEL     # 442 (2 spare)

PACK_VOLTAGE_V    = N_SERIES * CELL_VOLTAGE_V         # 48.1 V
PACK_CAPACITY_AH  = N_PARALLEL * CELL_CAPACITY_AH     # 115.6 Ah
PACK_ENERGY_WH    = PACK_VOLTAGE_V * PACK_CAPACITY_AH # 5,561 Wh ≈ 5.56 kWh

CELL_ENERGY_WH    = CELL_VOLTAGE_V * CELL_CAPACITY_AH # 12.58 Wh / cell

SOC_MAX = 0.95   # upper safety limit (avoid overcharge)
SOC_MIN = 0.15   # lower safety limit (avoid deep discharge)
SOC_INITIAL = 0.95  # start race fully charged

CHARGE_EFFICIENCY    = 0.95   # round-trip coulombic efficiency
DISCHARGE_EFFICIENCY = 0.97

# ── Motor & Drivetrain ────────────────────────────────────────────────────────
MOTOR_RATED_W    = 1000.0   # 1 kW rated power (continuous)
MOTOR_PEAK_W     = 1500.0   # peak short-burst power (~50% overload headroom)
MOTOR_EFFICIENCY = 0.92     # average electrical-to-mechanical efficiency
DRIVETRAIN_EFF   = 0.97     # gearbox / belt losses

# ── Solar Array ───────────────────────────────────────────────────────────────
# WSC Challenger class: max 4 m² monocrystalline silicon
SOLAR_AREA_M2      = 4.0    # m²
SOLAR_CELL_EFF     = 0.225  # 22.5% SunPower-grade cells
SOLAR_TEMP_COEFF   = -0.003 # power loss per °C above 25°C STC
SOLAR_CELL_TEMP_C  = 45.0   # typical operating cell temperature in outback
MPPT_EFFICIENCY    = 0.97   # maximum power point tracker

SOLAR_PEAK_W = (
    SOLAR_AREA_M2
    * 1000            # STC irradiance W/m²
    * SOLAR_CELL_EFF
    * (1 + SOLAR_TEMP_COEFF * (SOLAR_CELL_TEMP_C - 25))
    * MPPT_EFFICIENCY
)  # ≈ 823 W

# ── Vehicle Dynamics ──────────────────────────────────────────────────────────
VEHICLE_MASS_KG  = 180.0   # car body + driver (75 kg)
CD               = 0.10    # drag coefficient – highly aerodynamic monocoque
FRONTAL_AREA_M2  = 0.90    # m² frontal area
ROLLING_COEFF    = 0.003   # Crr for racing slicks on asphalt
AIR_DENSITY      = 1.15    # kg/m³  (outback altitude ~400 m avg, 35°C)
GRAVITY          = 9.81    # m/s²

# Auxiliary electrical loads (lights, GPS, telemetry)
AUX_LOAD_W = 30.0

# ── Simulation ────────────────────────────────────────────────────────────────
SIM_STEP_KM  = 1.0   # spatial resolution (km)
MIN_SPEED_KMH = 30.0  # never drop below this while racing
MAX_SPEED_KMH = 130.0 # absolute cap (tyres / road legal)
