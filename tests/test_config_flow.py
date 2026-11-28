"""Config flow tests."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.solarpaper.const import API_PATH, CONF_API_SECRET, DOMAIN

USER = {
    "solar_power": ["sensor.pv1_power", "sensor.pv2_power"],
    "solar_energy": "sensor.solar_energy_today",
    "load_power": "sensor.load_power",
    "load_energy": "sensor.load_energy_today",
}
GRID_SPLIT = {
    "grid_import_power": "sensor.grid_consumption",
    "grid_export_power": "sensor.feed_in",
    "grid_import_energy": "sensor.grid_consumption_energy_today",
    "grid_export_energy": "sensor.feed_in_energy_today",
}
BATTERY_SPLIT = {
    "battery_charge_power": "sensor.battery_charge",
    "battery_discharge_power": "sensor.battery_discharge",
    "battery_charge_energy": "sensor.battery_charge_today",
    "battery_discharge_energy": "sensor.battery_discharge_today",
    "battery_soc": "sensor.battery_soc",
}


async def _start(hass: HomeAssistant):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    return result


async def test_split_split(hass: HomeAssistant, foxess_sensors) -> None:
    """The FoxESS setup from CLAUDE.md: split grid, split battery."""
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER, "grid_mode": "split", "battery_mode": "split"}
    )
    assert result["step_id"] == "grid_split"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], GRID_SPLIT
    )
    assert result["step_id"] == "battery_split"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], BATTERY_SPLIT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    data = dict(result["data"])
    secret = data.pop(CONF_API_SECRET)
    assert len(secret) >= 43
    # The success dialog shows the secret and the path.
    assert result["description_placeholders"] == {"path": API_PATH, "secret": secret}
    assert data == {
        **USER,
        "grid_mode": "split",
        "battery_mode": "split",
        **GRID_SPLIT,
        **BATTERY_SPLIT,
    }


async def test_signed_signed_invert(hass: HomeAssistant, foxess_sensors) -> None:
    """Signed sensors with inverted sign, no load sensor."""
    result = await _start(hass)
    user = {k: v for k, v in USER.items() if not k.startswith("load")}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**user, "grid_mode": "signed", "battery_mode": "signed"}
    )
    assert result["step_id"] == "grid_signed"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "grid_power": "sensor.grid_ct",
            "grid_invert": True,
            "grid_import_energy": "sensor.grid_consumption_energy_today",
            "grid_export_energy": "sensor.feed_in_energy_today",
        },
    )
    assert result["step_id"] == "battery_signed"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "battery_power": "sensor.invbatpower",
            "battery_invert": True,
            "battery_charge_energy": "sensor.battery_charge_today",
            "battery_discharge_energy": "sensor.battery_discharge_today",
            "battery_soc": "sensor.battery_soc",
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["grid_invert"] is True
    assert result["data"]["battery_invert"] is True
    assert "load_power" not in result["data"]


async def test_no_battery(hass: HomeAssistant, foxess_sensors) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER, "grid_mode": "split", "battery_mode": "none"}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], GRID_SPLIT
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert "battery_soc" not in result["data"]


async def test_validation_errors(hass: HomeAssistant, foxess_sensors) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "solar_power": ["sensor.pv1_power", "sensor.no_stats_power"],
            "solar_energy": "sensor.solar_energy_today",
            "load_power": "sensor.weird_unit_power",
            "load_energy": "sensor.does_not_exist",
            "grid_mode": "split",
            "battery_mode": "split",
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {
        "solar_power": "no_state_class",
        "load_power": "bad_unit_power",
        "load_energy": "entity_not_found",
    }


async def test_secrets_are_unique(hass: HomeAssistant, foxess_sensors) -> None:
    secrets = set()
    for _ in range(2):
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {**USER, "grid_mode": "split", "battery_mode": "none"}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], GRID_SPLIT
        )
        secrets.add(result["data"][CONF_API_SECRET])
    assert len(secrets) == 2


async def _options_entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data={CONF_API_SECRET: "old"})
    entry.add_to_hass(hass)
    return entry


async def test_options_show_secret(hass: HomeAssistant) -> None:
    entry = await _options_entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    assert result["description_placeholders"]["secret"] == "old"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"regenerate": False}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.data[CONF_API_SECRET] == "old"


async def test_options_regenerate(hass: HomeAssistant) -> None:
    entry = await _options_entry(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"regenerate": True}
    )
    assert result["step_id"] == "regenerated"
    new = entry.data[CONF_API_SECRET]
    assert new != "old" and len(new) >= 43
    assert result["description_placeholders"]["secret"] == new
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
