"""
Battery pack model for the WSC solar car.

Pack is derived from the 20 kg weight limit and 45 g / 3.7 V / 3.4 Ah cells.
Topology: 13S 34P → 48.1 V nominal, 115.6 Ah, ≈ 5.56 kWh usable.
"""

from __future__ import annotations
from dataclasses import dataclass, field
import numpy as np
from . import config as cfg


@dataclass
class BatteryState:
    """Mutable snapshot of battery at a simulation instant."""
    soc: float = cfg.SOC_INITIAL       # state-of-charge [0..1]
    energy_wh: float = field(init=False)

    def __post_init__(self):
        self.energy_wh = self.soc * cfg.PACK_ENERGY_WH

    def usable_energy_wh(self) -> float:
        """Energy available above the minimum SoC floor."""
        floor = cfg.SOC_MIN * cfg.PACK_ENERGY_WH
        return max(0.0, self.energy_wh - floor)

    def headroom_wh(self) -> float:
        """Capacity remaining before hitting the SoC ceiling."""
        ceiling = cfg.SOC_MAX * cfg.PACK_ENERGY_WH
        return max(0.0, ceiling - self.energy_wh)

    def update(self, power_net_w: float, dt_s: float) -> float:
        """
        Apply net power to/from pack for dt_s seconds.

        Positive power_net_w  → charging (energy flows IN to pack).
        Negative power_net_w  → discharging (energy flows OUT of pack).

        Returns the actual power applied (may be clipped by SoC limits).
        """
        energy_delta_wh = power_net_w * dt_s / 3600.0

        if energy_delta_wh >= 0:
            # Charging – apply coulombic efficiency loss
            actual_delta = energy_delta_wh * cfg.CHARGE_EFFICIENCY
            headroom = self.headroom_wh()
            actual_delta = min(actual_delta, headroom)
        else:
            # Discharging – energy drawn is larger than Wh removed from pack
            actual_delta = energy_delta_wh / cfg.DISCHARGE_EFFICIENCY
            usable = self.usable_energy_wh()
            actual_delta = max(actual_delta, -usable)

        self.energy_wh = np.clip(
            self.energy_wh + actual_delta,
            cfg.SOC_MIN * cfg.PACK_ENERGY_WH,
            cfg.SOC_MAX * cfg.PACK_ENERGY_WH,
        )
        self.soc = self.energy_wh / cfg.PACK_ENERGY_WH
        return actual_delta * 3600.0 / dt_s  # actual power W

    def reset(self, soc: float = cfg.SOC_INITIAL):
        self.soc = soc
        self.energy_wh = soc * cfg.PACK_ENERGY_WH


def pack_info() -> dict:
    """Return a dictionary of pack specification values."""
    return {
        "n_cells_total":        cfg.N_CELLS,
        "n_cells_used":         cfg.N_CELLS_USED,
        "topology":             f"{cfg.N_SERIES}S {cfg.N_PARALLEL}P",
        "pack_voltage_nominal_V": round(cfg.PACK_VOLTAGE_V, 1),
        "pack_capacity_Ah":     round(cfg.PACK_CAPACITY_AH, 1),
        "pack_energy_Wh":       round(cfg.PACK_ENERGY_WH, 0),
        "pack_energy_kWh":      round(cfg.PACK_ENERGY_WH / 1000, 3),
        "usable_energy_Wh":     round((cfg.SOC_MAX - cfg.SOC_MIN) * cfg.PACK_ENERGY_WH, 0),
        "mass_kg":              cfg.BATTERY_TOTAL_MASS_G / 1000,
        "energy_density_Wh_kg": round(cfg.PACK_ENERGY_WH / (cfg.BATTERY_TOTAL_MASS_G / 1000), 1),
    }
