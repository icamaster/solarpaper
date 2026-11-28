"""HTTP endpoint tests."""

from __future__ import annotations

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from custom_components.solarpaper.const import (
    API_PATH,
    CONF_API_SECRET,
    DOMAIN,
    PAYLOAD_VERSION,
)

SECRET = "s" * 43
OTHER_SECRET = "o" * 43


def _auth(secret: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {secret}"}


async def _setup(hass: HomeAssistant, secret: str = SECRET) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_API_SECRET: secret}, title="solarpaper"
    )
    entry.add_to_hass(hass)
    if DOMAIN in hass.config.components:
        assert await hass.config_entries.async_setup(entry.entry_id)
    else:
        assert await async_setup_component(hass, DOMAIN, {})
    await hass.async_block_till_done()
    return entry


async def test_payload(hass: HomeAssistant, hass_client_no_auth) -> None:
    await _setup(hass)
    client = await hass_client_no_auth()
    resp = await client.get(API_PATH, headers=_auth(SECRET))
    assert resp.status == 200
    assert resp.headers["Cache-Control"] == "no-store"
    data = await resp.json()
    assert data["version"] == PAYLOAD_VERSION
    assert data["generated_at"]
    assert len(data["series"]["solar_w"]) == 96
    assert len(data["grid_hourly"]["import_kwh"]) == 24
    assert set(data) >= {"recent", "today", "series", "grid_hourly", "timezone"}


async def test_missing_header(hass: HomeAssistant, hass_client_no_auth) -> None:
    await _setup(hass)
    client = await hass_client_no_auth()
    resp = await client.get(API_PATH)
    assert resp.status == 401


async def test_wrong_secret(hass: HomeAssistant, hass_client_no_auth) -> None:
    await _setup(hass)
    client = await hass_client_no_auth()
    for headers in (
        _auth(OTHER_SECRET),
        _auth(""),
        _auth(SECRET[:-1]),
        {"Authorization": SECRET},  # no "Bearer "
    ):
        resp = await client.get(API_PATH, headers=headers)
        assert resp.status == 401, headers


async def test_ha_token_rejected(hass: HomeAssistant, hass_client) -> None:
    """A valid Home Assistant token must not be enough."""
    await _setup(hass)
    client = await hass_client()  # sends a valid HA access token
    resp = await client.get(API_PATH)
    assert resp.status == 401


async def test_wrong_secret_notifies(hass: HomeAssistant, hass_client_no_auth) -> None:
    """Failed attempts go through HA's failed-login handling."""
    await _setup(hass)
    client = await hass_client_no_auth()
    await client.get(API_PATH, headers=_auth(OTHER_SECRET))
    await hass.async_block_till_done()
    from homeassistant.components import persistent_notification

    notifications = persistent_notification._async_get_or_create_notifications(hass)
    assert any("invalid authentication" in n["message"] for n in notifications.values())


async def test_secret_selects_entry(hass: HomeAssistant, hass_client_no_auth) -> None:
    await _setup(hass, SECRET)
    await _setup(hass, OTHER_SECRET)
    client = await hass_client_no_auth()
    for secret in (SECRET, OTHER_SECRET):
        resp = await client.get(API_PATH, headers=_auth(secret))
        assert resp.status == 200


async def test_unloaded_entry(hass: HomeAssistant, hass_client_no_auth) -> None:
    entry = await _setup(hass)
    assert await hass.config_entries.async_unload(entry.entry_id)
    client = await hass_client_no_auth()
    resp = await client.get(API_PATH, headers=_auth(SECRET))
    assert resp.status == 503
