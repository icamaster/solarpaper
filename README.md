# solarpaper

A daily solar, battery and grid dashboard for e-paper screens, with the data
coming from Home Assistant. It is made for [TRMNL](https://trmnl.com) devices
served by a self-hosted [Larapaper](https://github.com/usetrmnl/larapaper)
instance, and works with any inverter whose sensors are in Home Assistant.

![solarpaper on an 800×480 2-bit e-paper screen](docs/screenshot.png)

*Simulated winter day with overnight grid charging, rendered in the 4 greys
of a TRMNL OG.*

## What it shows

- **Today's totals:** solar produced, usage, grid in / out (kWh), and
  self-sufficiency, calculated like the gauge on Home Assistant's Energy
  dashboard.
- **Chart, 00:00 to 24:00:** solar (grey area), usage (black line) and battery
  level (dashed line), in 15-minute steps.
- **Battery:** level, charging or discharging and how fast, energy in and out
  today.
- **Where the energy went:** how much solar went to usage, the battery and the
  grid, and which sources supplied your usage. This is worked out every 5
  minutes, so battery energy charged from the grid at night never counts as
  solar.
- **Last 30 minutes:** average solar, usage and grid power.

The screen refreshes about every 30 minutes, so it shows averages rather than
second-by-second values.

## How it works

solarpaper has two parts, released together:

1. **A Home Assistant integration** (`custom_components/solarpaper`). It reads
   Home Assistant's long-term statistics for the sensors you choose, does all
   the calculations, and serves a small JSON payload (about 3 KB) at
   `/api/solarpaper`.
2. **A Larapaper recipe** (`trmnl/`). Larapaper polls that endpoint and renders
   the screen with the TRMNL framework and Highcharts.

## Requirements

- Home Assistant 2026.10 or newer, with the recorder enabled (the default).
- Sensors for solar, grid and (optionally) battery, each with a **state
  class**, so Home Assistant keeps long-term statistics for them. Power can be
  in W or kW, energy in Wh or kWh.
- Larapaper 0.49.0 or newer (tested with 0.49.0), able to reach your Home
  Assistant over HTTPS and to load scripts from trmnl.com.

## Install the Home Assistant integration

**Marketplace:** in Home Assistant, go to **Settings → Marketplace**, add
`https://github.com/icamaster/solarpaper` as a custom repository (type:
integration), install **solarpaper**, then restart Home Assistant.

**Manually:** copy `custom_components/solarpaper/` into the
`custom_components/` folder next to your `configuration.yaml`, then restart
Home Assistant.

## Set it up

1. Go to **Settings → Devices & services → Add integration → solarpaper**.
2. Check the sensors. solarpaper fills in the fields it recognises from your
   sensors' names (for example `pv1_power`, `load_power`, `feed_in`,
   `battery_soc`), so usually you only need to confirm them.
   - **Solar power:** one or more sensors; several are added up (one per PV
     string, for example).
   - **Usage power / energy:** optional. If left empty, usage is calculated
     from solar, grid and battery.
   - **Grid and battery:** either separate sensors (import / export, charge /
     discharge) or one signed sensor. With a signed sensor, turn on **Invert
     sign** if it is negative while importing (grid) or positive while
     discharging (battery).
3. The last dialog shows the **endpoint path and a secret**. You need both for
   Larapaper. You can see the secret again, or replace it, with the
   integration's **Configure** button.

To test it from another computer:

```sh
curl -H "Authorization: Bearer <secret>" https://<your-home-assistant>/api/solarpaper
```

## Install the Larapaper recipe

- **From the recipe catalog** (once it is listed there): in Larapaper, find
  **solarpaper** in the community recipe catalog and install it.
- **From a release:** download `solarpaper-recipe.zip` from the
  [latest release](https://github.com/icamaster/solarpaper/releases/latest),
  then use **Plugins → Import recipe** in Larapaper.

Then fill in the recipe settings:

| Setting | Value |
|---|---|
| Home Assistant URL | The address Larapaper can reach, e.g. `https://homeassistant.example.com` (no trailing slash) |
| solarpaper secret | The secret from the integration setup |
| Title | Optional, defaults to "Daily Solar" |

Add the recipe to your device's playlist.

### Refreshing less often at night

The recipe asks for fresh data every 30 minutes, but how often the device
wakes is set in Larapaper. To save battery at night, use two playlists with
solarpaper in both: a day playlist (for example 06:00–23:00, refresh every 30
minutes) and a night playlist (23:00–06:00, refresh every 2–3 hours).
Larapaper's device sleep mode also works, but shows a sleep image instead of
the dashboard.

## Security

The endpoint does **not** use a Home Assistant token. A Home Assistant
long-lived token carries all the rights of its user and would be stored in
Larapaper. solarpaper generates its own random secret instead, which only
gives read access to the dashboard data.

- Requests without the right secret get `401` and count as failed logins in
  Home Assistant (logged, notified, and banned if you enabled `ip_ban_enabled`).
- Each setup has its own secret; you can replace it at any time under
  **Configure**, and the old one stops working immediately.
- Use HTTPS between Larapaper and Home Assistant.

## The JSON payload

The recipe only reads this payload, so you can also build your own screens on
it. Units are W, kWh and %. Grid power above 0 means import; battery power
above 0 means charging. Lists cover the local day from 00:00 in 15-minute
slots, with `null` for the future and for gaps.

```json
{
  "version": 1,
  "generated_at": "2026-11-28T19:30:00+00:00",
  "timezone": "Europe/London",
  "recent": { "avg_min": 30, "solar_w": 0, "load_w": 774, "grid_w": 0,
              "battery_w": -774, "battery_soc": 65 },
  "today": { "solar_kwh": 8.7, "load_kwh": 10.0,
             "grid_import_kwh": 8.2, "grid_export_kwh": 3.8,
             "battery_charge_kwh": 9.3, "battery_discharge_kwh": 6.3,
             "self_sufficiency_pct": 18,
             "solar_to":  { "home_kwh": 2.8, "battery_kwh": 2.1, "grid_kwh": 3.8 },
             "home_from": { "solar_kwh": 2.8, "battery_kwh": 6.3, "grid_kwh": 1.0 } },
  "series": { "interval_min": 15, "start": "00:00",
              "solar_w": [], "load_w": [], "battery_soc": [] },
  "grid_hourly": { "import_kwh": [], "export_kwh": [] }
}
```

The full example is in [`trmnl/sample-data.json`](trmnl/sample-data.json).

## Development

- Tests use `pytest-homeassistant-custom-component`
  (`pip install -r requirements_test.txt`, then `python -m pytest`). Home
  Assistant does not run on native Windows; use WSL or Linux.
- Recipe previews: run `python scripts/sample_server.py` and `trmnlp serve`
  (in `trmnl/`), then `python scripts/preview.py full` (needs Pillow and
  Microsoft Edge). `scripts/make_sample.py` regenerates the sample data.
- `python scripts/build_recipe.py` builds `dist/solarpaper-recipe.zip`.

## License

[MIT](LICENSE)
