"""Constants for solarpaper."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "solarpaper"

# Payload contract version served by the endpoint. Bump only on breaking
# changes; the Larapaper recipe checks it.
PAYLOAD_VERSION: Final = 1

API_PATH: Final = "/api/solarpaper"

# --- Config entry data keys -------------------------------------------------

# Per-entry bearer secret for the endpoint. Deliberately not a Home Assistant
# token: if it leaks, it only exposes this entry's energy data.
CONF_API_SECRET: Final = "api_secret"

CONF_SOLAR_POWER: Final = "solar_power"  # list of entity ids, summed
CONF_SOLAR_ENERGY: Final = "solar_energy"
CONF_LOAD_POWER: Final = "load_power"  # optional, derived when missing
CONF_LOAD_ENERGY: Final = "load_energy"  # optional, derived when missing

CONF_GRID_MODE: Final = "grid_mode"
CONF_GRID_IMPORT_POWER: Final = "grid_import_power"
CONF_GRID_EXPORT_POWER: Final = "grid_export_power"
CONF_GRID_POWER: Final = "grid_power"  # signed
CONF_GRID_INVERT: Final = "grid_invert"
CONF_GRID_IMPORT_ENERGY: Final = "grid_import_energy"
CONF_GRID_EXPORT_ENERGY: Final = "grid_export_energy"

CONF_BATTERY_MODE: Final = "battery_mode"
CONF_BATTERY_CHARGE_POWER: Final = "battery_charge_power"
CONF_BATTERY_DISCHARGE_POWER: Final = "battery_discharge_power"
CONF_BATTERY_POWER: Final = "battery_power"  # signed
CONF_BATTERY_INVERT: Final = "battery_invert"
CONF_BATTERY_CHARGE_ENERGY: Final = "battery_charge_energy"
CONF_BATTERY_DISCHARGE_ENERGY: Final = "battery_discharge_energy"
CONF_BATTERY_SOC: Final = "battery_soc"

# --- Modes ------------------------------------------------------------------

MODE_SPLIT: Final = "split"  # two non-negative sensors (import/export, charge/discharge)
MODE_SIGNED: Final = "signed"  # one signed sensor
MODE_NONE: Final = "none"  # battery only: no battery

GRID_MODES: Final = [MODE_SPLIT, MODE_SIGNED]
BATTERY_MODES: Final = [MODE_NONE, MODE_SPLIT, MODE_SIGNED]

# Signed-sensor conventions used by the payload (and by the "invert" toggle):
#   grid    > 0 = import,   < 0 = export
#   battery > 0 = charging, < 0 = discharging

# --- Units ------------------------------------------------------------------

# Factor to convert to the internal units (W for power, kWh for energy).
POWER_UNITS_TO_W: Final = {"W": 1.0, "kW": 1000.0, "MW": 1_000_000.0}
ENERGY_UNITS_TO_KWH: Final = {"Wh": 0.001, "kWh": 1.0, "MWh": 1000.0}
PERCENT_UNITS: Final = {"%"}
