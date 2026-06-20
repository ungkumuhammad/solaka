# Solaka – WSC Solar Car Energy Model

Energy modelling suite for a solar car competing in the **Bridgestone World Solar Challenge (WSC)** Challenger Class: Darwin → Adelaide, ~3,022 km.

## Quick start

```bash
pip install -r requirements.txt
python scripts/run_simulation.py          # full report + simulation
python scripts/run_simulation.py --cloud 0.8   # 80% clear-sky sensitivity
python scripts/run_simulation.py --csv    # also export segment CSV
```

## Model structure

```
src/solaka/
├── config.py        – all parameters (battery, motor, solar, race rules)
├── route.py         – Darwin→Adelaide elevation profile (cubic-spline interpolation)
├── battery.py       – Li-ion pack model (SoC tracking, charge/discharge efficiency)
├── solar.py         – clear-sky irradiance & panel power (Linke-turbidity model)
├── vehicle.py       – drag / rolling / grade force → power vs speed
├── energy_model.py  – SoC-tracking speed strategy + day simulation
└── simulation.py    – 3-day race runner + summary printer
```

## Key specifications (as given)

| Parameter | Value |
|-----------|-------|
| Battery weight | 20 kg |
| Cell (Li-ion) | 45 g · 3.7 V · 3.4 Ah |
| Pack topology | 13S 34P → **48.1 V · 115.6 Ah · 5.56 kWh** |
| Motor (rated) | **1.0 kW** |
| Solar array | 4 m² @ 22.5 % η → **821 W peak** |
| Vehicle mass | 180 kg (car + driver) |
| Aero | Cd = 0.10, A = 0.90 m² |

## Race scenario

| Item | Value |
|------|-------|
| Route | Darwin → Adelaide, 3,022 km (Stuart Highway) |
| Driving window | 08:00–17:00 (9 h/day) |
| Days allowed | 3 |
| Required average speed | **111.9 km/h** |

## Critical finding – motor is the speed limiter

```
Power at 112 km/h  :  1,957 W   <- needed
Motor rated        :  1,000 W   <- available
Max speed (1 kW)   :     87 km/h
```

Solar panels do **not** increase top speed — they reduce battery draw at any speed.
Upgrading the motor is the only way to raise maximum speed.

| Motor | Top speed | 3-day distance | Finish? |
|-------|-----------|----------------|---------|
| 1.0 kW (current) | 87 km/h | 2,356 km | No |
| 1.5 kW | 102 km/h | 2,742 km | No |
| **2.0 kW** | **113 km/h** | **3,046 km** | **Yes** |
| 2.5 kW | 122 km/h | 3,300 km | Yes |

## Simulation result (1 kW motor, clear sky)

```
Day 1: Darwin  -> km  659   73 km/h avg   SoC 95% -> 75%
Day 2: km  659 -> km 1339   76 km/h avg   SoC 75% -> 51%
Day 3: km 1339 -> km 2030   77 km/h avg   SoC 51% -> 26%

Total: 2,030 / 3,022 km covered  (SHORT by 992 km)
```

The SoC-tracking strategy evenly distributes the battery drawdown across all 3 days.
Upgrading to a 2 kW motor and keeping the same battery/solar closes the gap completely.
