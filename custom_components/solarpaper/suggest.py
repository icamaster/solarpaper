"""Guess sensors for the config flow from entity names.

Inverter integrations name their sensors predictably ("pv1_power",
"load_power", "feed_in", "battery_charge_today", "battery_soc"), so
common patterns pre-fill the form. Only separate (split) sensors are
guessed: a single signed sensor's direction can't be known from its name.
Every guess is only a pre-filled value; the config flow still validates
whatever the user submits.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant, State

from .const import (
    CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_CHARGE_POWER,
    CONF_BATTERY_DISCHARGE_ENERGY,
    CONF_BATTERY_DISCHARGE_POWER,
    CONF_BATTERY_MODE,
    CONF_BATTERY_SOC,
    CONF_GRID_EXPORT_ENERGY,
    CONF_GRID_EXPORT_POWER,
    CONF_GRID_IMPORT_ENERGY,
    CONF_GRID_IMPORT_POWER,
    CONF_GRID_MODE,
    CONF_LOAD_ENERGY,
    CONF_LOAD_POWER,
    CONF_SOLAR_ENERGY,
    CONF_SOLAR_POWER,
    MODE_NONE,
    MODE_SPLIT,
)

Valid = Callable[[str, str], bool]  # (config key, entity_id) -> usable?


# --- patterns -----------------------------------------------------------------

# Never guess sensors whose id contains these (settings, limits, forecasts).
_SKIP = r"forecast|estimat|predict|max|min|limit|setting|target|voltage|current|temp"

_NOT_LOAD = r"grid|batt|pv|solar|feed|export|import"
_IMPORT = r"grid_consumption|grid_import|from_grid|import"
_EXPORT = r"feed_in|grid_export|to_grid|export|grid_return"
_NOTHING = r"^$"

# key -> (device_class, must match, must not match), on id + friendly name
_PATTERNS: dict[str, tuple[str, str, str]] = {
    CONF_LOAD_POWER: ("power", r"load|house|home|consumption_power", _NOT_LOAD),
    CONF_LOAD_ENERGY: ("energy", r"load|house|home", _NOT_LOAD),
    CONF_SOLAR_ENERGY: ("energy", r"solar|pv", r"pv\d|yield"),
    CONF_GRID_IMPORT_POWER: ("power", _IMPORT, r"export|feed"),
    CONF_GRID_EXPORT_POWER: ("power", _EXPORT, r"import|consumption"),
    CONF_GRID_IMPORT_ENERGY: ("energy", _IMPORT, r"export|feed"),
    CONF_GRID_EXPORT_ENERGY: ("energy", _EXPORT, r"import|consumption"),
    CONF_BATTERY_CHARGE_POWER: ("power", r"batt\w*_charge|charge_power", r"discharge"),
    CONF_BATTERY_DISCHARGE_POWER: ("power", r"batt\w*_discharge|discharge_power", _NOTHING),
    CONF_BATTERY_CHARGE_ENERGY: ("energy", r"batt\w*_charge", r"discharge"),
    CONF_BATTERY_DISCHARGE_ENERGY: ("energy", r"batt\w*_discharge", _NOTHING),
    CONF_BATTERY_SOC: ("battery", r"soc|state_of_charge", r"soh|on_grid"),
}
# Solar power is special: one combined sensor, or one per PV string.
_SOLAR_POWER = re.compile(r"(?:pv|solar)(\d*)_?power")


def _text(state: State) -> str:
    name = str(state.attributes.get("friendly_name", ""))
    return re.sub(r"[^a-z0-9]+", "_", f"{state.object_id} {name}".lower())


def _numeric(state: State) -> bool:
    try:
        float(state.state)
    except ValueError:
        return False
    return True


def _rank(state: State, device_class: str) -> tuple:
    """Lower is better: live value first, daily counters, then short ids."""
    daily = device_class == "energy" and re.search(r"today|daily", state.object_id)
    return (not _numeric(state), not daily, len(state.entity_id))


def _from_names(hass: HomeAssistant, valid: Valid) -> dict[str, Any]:
    sensors = [
        s
        for s in hass.states.async_all("sensor")
        if s.attributes.get("state_class") and s.attributes.get("device_class")
    ]
    out: dict[str, Any] = {}
    for key, (device_class, include, exclude) in _PATTERNS.items():
        matches = [
            s
            for s in sensors
            if s.attributes["device_class"] == device_class
            and re.search(include, _text(s))
            and not re.search(exclude, _text(s))
            and not re.search(_SKIP, s.object_id)
            and valid(key, s.entity_id)
        ]
        if matches:
            out[key] = min(matches, key=lambda s: _rank(s, device_class)).entity_id

    # Solar power: one total sensor if it works, else every PV string.
    total, strings = None, {}
    for s in sensors:
        if s.attributes["device_class"] != "power" or re.search(_SKIP, s.object_id):
            continue
        m = _SOLAR_POWER.search(s.object_id)
        if not m or not _numeric(s) or not valid(CONF_SOLAR_POWER, s.entity_id):
            continue
        if m.group(1):
            strings.setdefault(m.group(1), s.entity_id)
        elif total is None:
            total = s.entity_id
    if total:
        out[CONF_SOLAR_POWER] = [total]
    elif strings:
        out[CONF_SOLAR_POWER] = [strings[k] for k in sorted(strings, key=int)]
    return out


# --- combine ------------------------------------------------------------------

_BATTERY_KEYS = {
    CONF_BATTERY_SOC,
    CONF_BATTERY_CHARGE_POWER,
    CONF_BATTERY_DISCHARGE_POWER,
    CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_DISCHARGE_ENERGY,
}


def suggest(hass: HomeAssistant, valid: Valid) -> dict[str, Any]:
    """Return guessed config values (config key -> value), modes included."""
    suggested = _from_names(hass, valid)
    suggested[CONF_GRID_MODE] = MODE_SPLIT
    suggested[CONF_BATTERY_MODE] = (
        MODE_SPLIT if _BATTERY_KEYS & suggested.keys() else MODE_NONE
    )
    return suggested
