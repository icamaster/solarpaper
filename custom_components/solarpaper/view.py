"""HTTP endpoint that Larapaper polls.

GET /api/solarpaper
Header: Authorization: Bearer <solarpaper secret>

The secret is generated per config entry (shown after setup and in the
entry's options) and also selects which entry is served. Home Assistant
tokens are deliberately not accepted: a leaked secret must only expose
energy data, never control of Home Assistant.
"""

from __future__ import annotations

from http import HTTPStatus

from aiohttp import hdrs, web

from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.components.http.ban import process_wrong_login
from homeassistant.config_entries import ConfigEntryState
from homeassistant.util import dt as dt_util

from .const import API_PATH
from .sample import build_sample
from .secret import find_entry

_BEARER = "Bearer "


class SolarpaperView(HomeAssistantView):
    """Serve the dashboard payload for the entry matching the secret."""

    url = API_PATH
    name = "api:solarpaper"
    requires_auth = False  # own secret, checked below

    async def get(self, request: web.Request) -> web.Response:
        hass = request.app[KEY_HASS]

        header = request.headers.get(hdrs.AUTHORIZATION, "")
        entry = None
        if header.startswith(_BEARER):
            entry = find_entry(hass, header[len(_BEARER) :].strip())
        if entry is None:
            # Counts toward Home Assistant's IP ban (http: ip_ban_enabled).
            await process_wrong_login(request)
            return self.json_message("Unauthorized", HTTPStatus.UNAUTHORIZED)

        if entry.state is not ConfigEntryState.LOADED:
            return self.json_message(
                "solarpaper entry not loaded", HTTPStatus.SERVICE_UNAVAILABLE
            )

        # TODO(step 3): replace with aggregation from recorder statistics.
        payload = build_sample()
        payload["generated_at"] = dt_util.now().isoformat(timespec="seconds")
        payload["timezone"] = hass.config.time_zone
        return self.json(payload, headers={hdrs.CACHE_CONTROL: "no-store"})
