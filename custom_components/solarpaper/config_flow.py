"""Config flow for solarpaper.

Steps:
  user            solar + load sensors, choose grid and battery modes
  grid_split      import/export power + energy sensors
  grid_signed     one signed power sensor (+ invert) + import/export energy
  battery_split   charge/discharge power + energy sensors + SoC
  battery_signed  one signed power sensor (+ invert) + charge/discharge energy + SoC

On creation an endpoint secret is generated and shown once in the success
dialog. The options flow shows it again and can regenerate it.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import ATTR_UNIT_OF_MEASUREMENT
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    API_PATH,
    CONF_API_SECRET,
    BATTERY_MODES,
    CONF_BATTERY_CHARGE_ENERGY,
    CONF_BATTERY_CHARGE_POWER,
    CONF_BATTERY_DISCHARGE_ENERGY,
    CONF_BATTERY_DISCHARGE_POWER,
    CONF_BATTERY_INVERT,
    CONF_BATTERY_MODE,
    CONF_BATTERY_POWER,
    CONF_BATTERY_SOC,
    CONF_GRID_EXPORT_ENERGY,
    CONF_GRID_EXPORT_POWER,
    CONF_GRID_IMPORT_ENERGY,
    CONF_GRID_IMPORT_POWER,
    CONF_GRID_INVERT,
    CONF_GRID_MODE,
    CONF_GRID_POWER,
    CONF_LOAD_ENERGY,
    CONF_LOAD_POWER,
    CONF_SOLAR_ENERGY,
    CONF_SOLAR_POWER,
    DOMAIN,
    ENERGY_UNITS_TO_KWH,
    GRID_MODES,
    MODE_NONE,
    MODE_SIGNED,
    MODE_SPLIT,
    PERCENT_UNITS,
    POWER_UNITS_TO_W,
)
from .secret import generate_secret
from .suggest import suggest

ATTR_STATE_CLASS = "state_class"

POWER = "power"
ENERGY = "energy"
PERCENT = "percent"

_UNITS: dict[str, set[str]] = {
    POWER: set(POWER_UNITS_TO_W),
    ENERGY: set(ENERGY_UNITS_TO_KWH),
    PERCENT: set(PERCENT_UNITS),
}

# Which kind of sensor each config key expects.
_KINDS: dict[str, str] = {
    CONF_SOLAR_POWER: POWER,
    CONF_SOLAR_ENERGY: ENERGY,
    CONF_LOAD_POWER: POWER,
    CONF_LOAD_ENERGY: ENERGY,
    CONF_GRID_IMPORT_POWER: POWER,
    CONF_GRID_EXPORT_POWER: POWER,
    CONF_GRID_POWER: POWER,
    CONF_GRID_IMPORT_ENERGY: ENERGY,
    CONF_GRID_EXPORT_ENERGY: ENERGY,
    CONF_BATTERY_CHARGE_POWER: POWER,
    CONF_BATTERY_DISCHARGE_POWER: POWER,
    CONF_BATTERY_POWER: POWER,
    CONF_BATTERY_CHARGE_ENERGY: ENERGY,
    CONF_BATTERY_DISCHARGE_ENERGY: ENERGY,
    CONF_BATTERY_SOC: PERCENT,
}

_DEVICE_CLASS = {POWER: "power", ENERGY: "energy", PERCENT: "battery"}


def _entity(kind: str, multiple: bool = False) -> selector.EntitySelector:
    return selector.EntitySelector(
        selector.EntitySelectorConfig(
            domain="sensor", device_class=_DEVICE_CLASS[kind], multiple=multiple
        )
    )


def _mode(options: list[str], key: str) -> selector.SelectSelector:
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=options,
            translation_key=key,
            mode=selector.SelectSelectorMode.LIST,
        )
    )


class SolarpaperConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for solarpaper."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}
        self._suggested: dict[str, Any] = {}

    # -- validation ---------------------------------------------------------

    def _validate(self, user_input: dict[str, Any]) -> dict[str, str]:
        """Check every selected sensor exists, has a state_class and a known unit.

        Returns a field -> error key map (empty when valid).
        """
        errors: dict[str, str] = {}
        for key, value in user_input.items():
            if key not in _KINDS or not value:
                continue
            for entity_id in value if isinstance(value, list) else [value]:
                if error := self._entity_error(key, entity_id):
                    errors[key] = error
                    break
        return errors

    def _entity_error(self, key: str, entity_id: str) -> str | None:
        kind = _KINDS[key]
        state = self.hass.states.get(entity_id)
        if state is None:
            return "entity_not_found"
        if not state.attributes.get(ATTR_STATE_CLASS):
            return "no_state_class"
        if state.attributes.get(ATTR_UNIT_OF_MEASUREMENT) not in _UNITS[kind]:
            return f"bad_unit_{kind}"
        return None

    def _form(
        self,
        step_id: str,
        schema: vol.Schema,
        user_input: dict[str, Any] | None,
        errors: dict[str, str],
    ) -> ConfigFlowResult:
        """Show a form pre-filled with what the user typed, else the guesses."""
        values = user_input if user_input is not None else self._suggested
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(schema, values),
            errors=errors,
        )

    # -- steps --------------------------------------------------------------

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._validate(user_input)
            if not errors:
                self._data.update(user_input)
                return await self._next_grid_step()
        elif not self._suggested:
            self._suggested = suggest(
                self.hass, lambda key, eid: self._entity_error(key, eid) is None
            )

        schema = vol.Schema(
            {
                vol.Required(CONF_SOLAR_POWER): _entity(POWER, multiple=True),
                vol.Required(CONF_SOLAR_ENERGY): _entity(ENERGY),
                vol.Optional(CONF_LOAD_POWER): _entity(POWER),
                vol.Optional(CONF_LOAD_ENERGY): _entity(ENERGY),
                vol.Required(CONF_GRID_MODE, default=MODE_SPLIT): _mode(
                    GRID_MODES, CONF_GRID_MODE
                ),
                vol.Required(CONF_BATTERY_MODE, default=MODE_SPLIT): _mode(
                    BATTERY_MODES, CONF_BATTERY_MODE
                ),
            }
        )
        return self._form("user", schema, user_input, errors)

    async def _next_grid_step(self) -> ConfigFlowResult:
        if self._data[CONF_GRID_MODE] == MODE_SIGNED:
            return await self.async_step_grid_signed()
        return await self.async_step_grid_split()

    async def _next_battery_step(self) -> ConfigFlowResult:
        mode = self._data[CONF_BATTERY_MODE]
        if mode == MODE_SIGNED:
            return await self.async_step_battery_signed()
        if mode == MODE_SPLIT:
            return await self.async_step_battery_split()
        return await self._create()

    async def async_step_grid_split(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        schema = vol.Schema(
            {
                vol.Required(CONF_GRID_IMPORT_POWER): _entity(POWER),
                vol.Required(CONF_GRID_EXPORT_POWER): _entity(POWER),
                vol.Required(CONF_GRID_IMPORT_ENERGY): _entity(ENERGY),
                vol.Required(CONF_GRID_EXPORT_ENERGY): _entity(ENERGY),
            }
        )
        return await self._sub_step(
            "grid_split", schema, user_input, self._next_battery_step
        )

    async def async_step_grid_signed(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        schema = vol.Schema(
            {
                vol.Required(CONF_GRID_POWER): _entity(POWER),
                vol.Required(CONF_GRID_INVERT, default=False): selector.BooleanSelector(),
                vol.Required(CONF_GRID_IMPORT_ENERGY): _entity(ENERGY),
                vol.Required(CONF_GRID_EXPORT_ENERGY): _entity(ENERGY),
            }
        )
        return await self._sub_step(
            "grid_signed", schema, user_input, self._next_battery_step
        )

    async def async_step_battery_split(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        schema = vol.Schema(
            {
                vol.Required(CONF_BATTERY_CHARGE_POWER): _entity(POWER),
                vol.Required(CONF_BATTERY_DISCHARGE_POWER): _entity(POWER),
                vol.Required(CONF_BATTERY_CHARGE_ENERGY): _entity(ENERGY),
                vol.Required(CONF_BATTERY_DISCHARGE_ENERGY): _entity(ENERGY),
                vol.Required(CONF_BATTERY_SOC): _entity(PERCENT),
            }
        )
        return await self._sub_step("battery_split", schema, user_input, self._create)

    async def async_step_battery_signed(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        schema = vol.Schema(
            {
                vol.Required(CONF_BATTERY_POWER): _entity(POWER),
                vol.Required(CONF_BATTERY_INVERT, default=False): selector.BooleanSelector(),
                vol.Required(CONF_BATTERY_CHARGE_ENERGY): _entity(ENERGY),
                vol.Required(CONF_BATTERY_DISCHARGE_ENERGY): _entity(ENERGY),
                vol.Required(CONF_BATTERY_SOC): _entity(PERCENT),
            }
        )
        return await self._sub_step("battery_signed", schema, user_input, self._create)

    async def _sub_step(
        self,
        step_id: str,
        schema: vol.Schema,
        user_input: dict[str, Any] | None,
        next_step: Callable[[], Awaitable[ConfigFlowResult]],
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = self._validate(user_input)
            if not errors:
                self._data.update(user_input)
                return await next_step()
        return self._form(step_id, schema, user_input, errors)

    async def _create(self) -> ConfigFlowResult:
        secret = generate_secret()
        return self.async_create_entry(
            title="solarpaper",
            data={**self._data, CONF_API_SECRET: secret},
            description_placeholders={"path": API_PATH, "secret": secret},
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return SolarpaperOptionsFlow()


class SolarpaperOptionsFlow(OptionsFlow):
    """Show the endpoint secret; optionally replace it."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            if not user_input.get("regenerate"):
                return self.async_create_entry(data=dict(self.config_entry.options))
            secret = generate_secret()
            self.hass.config_entries.async_update_entry(
                self.config_entry,
                data={**self.config_entry.data, CONF_API_SECRET: secret},
            )
            return await self.async_step_regenerated()

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {vol.Required("regenerate", default=False): selector.BooleanSelector()}
            ),
            description_placeholders={
                "path": API_PATH,
                "secret": self.config_entry.data.get(CONF_API_SECRET, ""),
            },
        )

    async def async_step_regenerated(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=dict(self.config_entry.options))
        return self.async_show_form(
            step_id="regenerated",
            data_schema=vol.Schema({}),
            description_placeholders={
                "path": API_PATH,
                "secret": self.config_entry.data[CONF_API_SECRET],
            },
        )
