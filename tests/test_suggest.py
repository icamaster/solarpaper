"""Guessing sensors from their names."""

from __future__ import annotations

import pytest

from homeassistant import config_entries
from homeassistant.core import HomeAssistant

from custom_components.solarpaper.const import DOMAIN
from custom_components.solarpaper.suggest import suggest

# A real FoxESS sensor list (entity, state, unit, device_class, state_class),
# plus non-inverter battery sensors (renamed) that must not be guessed.
USER_SENSORS = """
battery_charge|0|kW|power|measurement
battery_charge_today|0.0|kWh|energy|total_increasing
battery_charge_total|2.7|kWh|energy|total
battery_discharge|0.01|kW|power|measurement
battery_discharge_today|0.0|kWh|energy|total_increasing
battery_discharge_total|6.0|kWh|energy|total
battery_soc|10|%|battery|measurement
battery_soh|100|%|battery|measurement
bedroom_sensor_battery|100|%|battery|measurement
office_sensor_battery|100|%|battery|measurement
bms_kwh_remaining|11.52|kWh|energy|total
ct2_meter|0.0|kW|power|measurement
feed_in|0|kW|power|measurement
feed_in_energy_today|0.0|kWh|energy|total_increasing
feed_in_energy_total|0.4|kWh|energy|total
foxess_modbus_pv_power|unknown|kW|power|measurement
grid_consumption|0.341|kW|power|measurement
grid_consumption_energy_today|0.0|kWh|energy|total_increasing
grid_consumption_energy_total|9.5|kWh|energy|total
grid_ct|-0.341|kW|power|measurement
input_energy_today|0.0|kWh|energy|total_increasing
input_energy_total|0.9|kWh|energy|total
invbatpower|0.01|kW|power|measurement
living_room_sensor_battery|100|%|battery|measurement
load_energy_today|0.1|kWh|energy|total_increasing
load_power|0.341|kW|power|measurement
load_power_total|15.4|kWh|energy|total
max_soc|90|%|battery|measurement
min_soc|10|%|battery|measurement
min_soc_on_grid|10|%|battery|measurement
phone_battery_level|72|%|battery|measurement
pv1_energy_total|0.000|kWh|energy|total
pv1_power|0.0|kW|power|measurement
pv2_energy_total|0.000|kWh|energy|total
pv2_power|0.0|kW|power|measurement
rpower|0.0|kW|power|measurement
solar_energy_today|0.0|kWh|energy|total_increasing
solar_energy_total|3.7|kWh|energy|total
hallway_sensor_battery|100|%|battery|measurement
total_yield_today|0.0|kWh|energy|total_increasing
total_yield_total|6.5|kWh|energy|total
"""

EXPECTED = {
    "solar_power": ["sensor.pv1_power", "sensor.pv2_power"],
    "solar_energy": "sensor.solar_energy_today",
    "load_power": "sensor.load_power",
    "load_energy": "sensor.load_energy_today",
    "grid_mode": "split",
    "grid_import_power": "sensor.grid_consumption",
    "grid_export_power": "sensor.feed_in",
    "grid_import_energy": "sensor.grid_consumption_energy_today",
    "grid_export_energy": "sensor.feed_in_energy_today",
    "battery_mode": "split",
    "battery_charge_power": "sensor.battery_charge",
    "battery_discharge_power": "sensor.battery_discharge",
    "battery_charge_energy": "sensor.battery_charge_today",
    "battery_discharge_energy": "sensor.battery_discharge_today",
    "battery_soc": "sensor.battery_soc",
}


@pytest.fixture
def user_sensors(hass: HomeAssistant) -> None:
    for line in USER_SENSORS.strip().splitlines():
        name, state, unit, device_class, state_class = line.split("|")
        hass.states.async_set(
            f"sensor.{name}",
            state,
            {
                "unit_of_measurement": unit,
                "device_class": device_class,
                "state_class": state_class,
                "friendly_name": name.replace("_", " ").title(),
            },
        )


def _always_valid(key: str, entity_id: str) -> bool:
    return True


async def test_guesses_the_foxess_setup(hass: HomeAssistant, user_sensors) -> None:
    assert suggest(hass, _always_valid) == EXPECTED


async def test_working_total_pv_sensor_wins(hass: HomeAssistant, user_sensors) -> None:
    """If the combined PV sensor reports a number, use it instead of strings."""
    hass.states.async_set(
        "sensor.foxess_modbus_pv_power",
        "1.2",
        {"unit_of_measurement": "kW", "device_class": "power", "state_class": "measurement"},
    )
    assert suggest(hass, _always_valid)["solar_power"] == ["sensor.foxess_modbus_pv_power"]


async def test_no_battery(hass: HomeAssistant) -> None:
    hass.states.async_set(
        "sensor.pv_power",
        "100",
        {"unit_of_measurement": "W", "device_class": "power", "state_class": "measurement"},
    )
    guess = suggest(hass, _always_valid)
    assert guess["solar_power"] == ["sensor.pv_power"]
    assert guess["battery_mode"] == "none"


async def test_invalid_sensors_are_not_guessed(hass: HomeAssistant, user_sensors) -> None:
    guess = suggest(hass, lambda key, eid: eid != "sensor.load_power")
    assert "load_power" not in guess


async def test_form_is_prefilled(hass: HomeAssistant, user_sensors) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    prefilled = {
        str(key): key.description["suggested_value"]
        for key in result["data_schema"].schema
        if key.description and "suggested_value" in key.description
    }
    assert prefilled == {
        k: EXPECTED[k]
        for k in (
            "solar_power",
            "solar_energy",
            "load_power",
            "load_energy",
            "grid_mode",
            "battery_mode",
        )
    }

    # Accepting every pre-filled value creates the same entry as before.
    result = await hass.config_entries.flow.async_configure(result["flow_id"], prefilled)
    assert result["step_id"] == "grid_split"
    grid = {
        str(k): k.description["suggested_value"] for k in result["data_schema"].schema
    }
    result = await hass.config_entries.flow.async_configure(result["flow_id"], grid)
    assert result["step_id"] == "battery_split"
    battery = {
        str(k): k.description["suggested_value"] for k in result["data_schema"].schema
    }
    result = await hass.config_entries.flow.async_configure(result["flow_id"], battery)
    data = dict(result["data"])
    data.pop("api_secret")
    assert data == EXPECTED
