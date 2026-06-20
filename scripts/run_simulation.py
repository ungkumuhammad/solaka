"""
Main entry point: run the WSC energy simulation and generate analysis outputs.

Usage:
    python scripts/run_simulation.py
    python scripts/run_simulation.py --cloud 0.8   # 80% clear sky
"""

import sys
import os
import argparse
import json

# Allow running from repo root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from solaka import config as cfg
from solaka.battery import pack_info
from solaka.route import route_summary
from solaka.vehicle import power_speed_table
from solaka.solar import solar_day_profile, sunrise_sunset
from solaka.simulation import run, print_summary, get_all_segments


def section(title: str):
    width = 60
    print(f"\n{'─'*width}")
    print(f"  {title}")
    print(f"{'─'*width}")


def print_pack_info():
    section("BATTERY PACK SPECIFICATION")
    pi = pack_info()
    for k, v in pi.items():
        print(f"  {k:<30} {v}")

    n_total  = cfg.N_CELLS
    n_used   = cfg.N_CELLS_USED
    n_spare  = n_total - n_used
    print(f"\n  Note: {n_spare} spare cell(s) not installed (weight margin)")


def print_route_info():
    section("ROUTE SUMMARY  (Darwin → Adelaide)")
    rs = route_summary()
    for k, v in rs.items():
        print(f"  {k:<30} {v}")


def print_power_speed():
    section("POWER vs SPEED  (flat road, grade = 0%)")
    print(f"  {'Speed':>8}  {'Wheel W':>9}  {'Motor elec W':>13}  {'Total W':>9}  "
          f"{'Motor cap %':>12}")
    for row in power_speed_table(0.0):
        v    = row["speed_kmh"]
        Pw   = row["P_wheel_W"]
        Pm   = row["P_motor_elec_W"]
        Pt   = row["P_total_W"]
        cap  = Pt / cfg.MOTOR_RATED_W * 100
        flag = " ← MOTOR LIMIT" if abs(Pt - cfg.MOTOR_RATED_W) < 50 else ""
        flag = " ✗ EXCEEDS MOTOR" if Pt > cfg.MOTOR_RATED_W + cfg.AUX_LOAD_W else flag
        print(f"  {v:>6} km/h  {Pw:>9.0f}  {Pm:>13.0f}  {Pt:>9.0f}  "
              f"{cap:>10.1f}%  {flag}")


def print_solar_day(lat_south: float = 23.7, label: str = "Alice Springs"):
    section(f"SOLAR PANEL OUTPUT  ({label}, 15 Oct)")
    print(f"  {'Hour':>6}  {'GHI W/m²':>9}  {'Panel W':>9}  {'Cumul Wh':>10}")
    profile = solar_day_profile(lat_south, 288, hours=[h * 0.5 for h in range(48)])
    cumul   = 0.0
    for h, P in profile:
        cumul += P * 0.5   # 30-min intervals
        if P > 1.0 or (int(h) == h and 5 <= h <= 20):
            ghi_approx = P / (cfg.SOLAR_AREA_M2 * cfg.SOLAR_CELL_EFF * cfg.MPPT_EFFICIENCY * 0.95)
            print(f"  {h:>4.1f}h  {ghi_approx:>9.0f}  {P:>9.0f}  {cumul:>10.0f}")


def print_feasibility():
    section("FEASIBILITY ANALYSIS")
    target_avg = cfg.TOTAL_DISTANCE_KM / (cfg.RACE_DAYS * (cfg.RACE_END_HOUR - cfg.RACE_START_HOUR))
    print(f"  Race distance      : {cfg.TOTAL_DISTANCE_KM} km")
    print(f"  Race days          : {cfg.RACE_DAYS}")
    print(f"  Daily driving hrs  : {cfg.RACE_END_HOUR - cfg.RACE_START_HOUR} h  (08:00–17:00)")
    print(f"  Total driving hrs  : {cfg.RACE_DAYS * (cfg.RACE_END_HOUR - cfg.RACE_START_HOUR)} h")
    print(f"  Required avg speed : {target_avg:.1f} km/h")
    print()

    # What power does the motor need at target speed?
    from solaka.vehicle import total_power_demand_w
    P_req = total_power_demand_w(target_avg, 0.0)
    print(f"  Power at {target_avg:.0f} km/h    : {P_req:.0f} W  "
          f"(motor rated: {cfg.MOTOR_RATED_W:.0f} W)")

    from solaka.vehicle import max_speed_flat_kmh, total_power_demand_w as tpd
    v_motor_only = max_speed_flat_kmh(cfg.MOTOR_RATED_W)
    print(f"  Max speed (motor rated 1 kW)  : {v_motor_only:.1f} km/h")
    print(f"  Solar role                    : reduces battery draw, does NOT increase top speed")
    print(f"  Solar energy per day (driving): ~{cfg.SOLAR_PEAK_W * 0.65 * 9:.0f} Wh "
          f"(saves ~{cfg.SOLAR_PEAK_W * 0.65 * 9 / cfg.MOTOR_RATED_W:.1f} h of battery)")
    print()

    # What motor is needed to complete 3 days?
    days_at_motor_max = cfg.TOTAL_DISTANCE_KM / (
        v_motor_only * cfg.RACE_DAYS * (cfg.RACE_END_HOUR - cfg.RACE_START_HOUR)
    )
    dist_3day = v_motor_only * cfg.RACE_DAYS * (cfg.RACE_END_HOUR - cfg.RACE_START_HOUR)
    deficit   = cfg.TOTAL_DISTANCE_KM - dist_3day
    motor_needed = tpd(target_avg, 0.0)

    print(f"  ⚠  GAP ANALYSIS:")
    print(f"     At 1 kW motor max ({v_motor_only:.0f} km/h) → "
          f"covers {dist_3day:.0f} km in 3 days  (short by {deficit:.0f} km)")
    print(f"     To finish in 3 days ({target_avg:.0f} km/h avg) → motor must deliver "
          f"{motor_needed:.0f} W ({motor_needed/1000:.1f} kW)")
    print(f"     Minimum motor upgrade: ~2.0 kW (covers full route with margin)")
    print(f"     With 1 kW motor: need {cfg.TOTAL_DISTANCE_KM / (v_motor_only * (cfg.RACE_END_HOUR - cfg.RACE_START_HOUR)):.1f} days "
          f"({cfg.TOTAL_DISTANCE_KM / (v_motor_only * (cfg.RACE_END_HOUR - cfg.RACE_START_HOUR)) * (cfg.RACE_END_HOUR - cfg.RACE_START_HOUR):.0f} driving hours)")


def print_upgrade_scenarios():
    """Show what motor upgrade achieves, using simplified physics."""
    section("MOTOR UPGRADE SCENARIOS  (flat road, 9 h/day × 3 days)")
    from solaka.vehicle import max_speed_flat_kmh, total_power_demand_w as tpd
    target_avg = cfg.TOTAL_DISTANCE_KM / (cfg.RACE_DAYS * (cfg.RACE_END_HOUR - cfg.RACE_START_HOUR))

    print(f"  {'Motor (W)':>10}  {'TopSpeed km/h':>14}  {'3-day dist km':>14}  "
          f"{'Needed (km)':>11}  {'OK?':>5}")
    for motor_w in [1000, 1500, 2000, 2500, 3000]:
        vmax = max_speed_flat_kmh(motor_w)
        dist = vmax * cfg.RACE_DAYS * (cfg.RACE_END_HOUR - cfg.RACE_START_HOUR)
        ok   = "✓" if dist >= cfg.TOTAL_DISTANCE_KM else "✗"
        note = " ← current" if motor_w == cfg.MOTOR_RATED_W else ""
        print(f"  {motor_w:>10}  {vmax:>14.1f}  {dist:>14.0f}  "
              f"{cfg.TOTAL_DISTANCE_KM:>11.0f}  {ok:>5}{note}")

    motor_needed = tpd(target_avg, 0.0)
    print(f"\n  Motor power to hit {target_avg:.0f} km/h : {motor_needed:.0f} W  "
          f"({motor_needed/1000:.2f} kW)")
    print(f"  Note: solar (~820 W peak) doesn't raise motor top speed –")
    print(f"        it reduces battery draw and extends range at any speed.")


def export_segments_csv(segments, path: str = "outputs/segments.csv"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    import csv
    if not segments:
        return
    keys = list(segments[0].__dataclass_fields__.keys())
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for s in segments:
            w.writerow({k: getattr(s, k) for k in keys})
    print(f"\n  Segment data exported → {path}")


def main():
    parser = argparse.ArgumentParser(description="WSC Solar Car Energy Simulation")
    parser.add_argument("--cloud", type=float, default=1.0,
                        help="Cloud factor 0–1 (1.0 = clear sky)")
    parser.add_argument("--csv",   action="store_true",
                        help="Export segment data to CSV")
    args = parser.parse_args()

    print_pack_info()
    print_route_info()
    print_power_speed()
    print_solar_day(23.7, "Alice Springs")
    print_feasibility()
    print_upgrade_scenarios()

    section(f"RACE SIMULATION  (cloud factor = {args.cloud:.2f})")
    result = run(cloud_factor=args.cloud)
    print_summary(result)

    if args.csv:
        segs = get_all_segments(result)
        export_segments_csv(segs)


if __name__ == "__main__":
    main()
