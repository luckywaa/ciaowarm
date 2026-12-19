# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Home Assistant custom integration (HACS-distributed) for Ciaowarm (小沃) heating products: thermostats, Ciaowarm wall-mounted boilers, manifolds (集分水器), and third-party boilers behind Starlink/Halowarm gateways. The integration is **cloud-polling only** — all device communication goes through the vendor REST API at `https://api.iwarm.com` (paths under `/ciaowarm/hass/v1/`: `device/info` for real-time state, `manifold/info` for manifolds, `boiler/day|month/gas|electric|dhw/water` for usage statistics). There is no local protocol.

The whole integration lives in `custom_components/ciaowarm/`. There is no build system, test suite, or linter — testing is manual: copy the `ciaowarm` folder into a Home Assistant config's `custom_components/` and restart HA.

## Architecture

### Data flow

1. `__init__.py:async_setup_entry` — authenticates with phone + authorization code (stored as config entry data; token sent in the `token` HTTP header), fetches the device list once, creates device-registry entries (a gateway parent device per `gateway_id`, then per-device entries `via_device`-linked to it), then builds a `XiaowoCoordinator` (`DataUpdateCoordinator`, 20 s interval) stored as `hass.data[DOMAIN][entry.entry_id] = {"coordinator": ..., "stats_coordinator": ..., "devices": device_list}`. It also removes stale registry entities via `_async_remove_stale_entities` (see "Stale entity cleanup" under Conventions).
   - After the device list it also fetches `manifold/info`; manifolds are appended to `device_list` and registered as devices `m{manifold_id}` (`via_device`-linked to their gateway, which is created on demand if absent). A manifold fetch failure or an account with no manifolds only logs a warning and does not block the rest of setup. `XiaowoCoordinator._async_update_data` polls `manifold/info` too, but only when at least one `XiaowoManifold` exists; a manifold poll failure keeps the previous values without failing the whole tick. `_link_valve_thermostat_names` resolves each valve's `th_id` to the thermostat name for entity attributes.
   - When at least one Ciaowarm boiler exists, a separate `XiaowoStatsCoordinator` (15 min interval, `STATS_UNAVAILABLE_AFTER_FAILURES = 4` ≈ 1 h grace) fetches gas/electric/DHW-water daily (last 30 days) and monthly (current year) statistics per boiler concurrently (`asyncio.gather`), storing `XiaowoBoilerStats` objects in `.stats` keyed by `boiler_id`. Dates are computed in `CN_TZ` (the cloud rejects dates beyond "today" in Beijing time; it omits zero-usage days/months and its monthly totals lag ~1 day). Single-endpoint failures keep previous values; only total failure counts toward the grace counter. Stats sensors are created only if the coordinator exists and stay available regardless of boiler `online`.
   - Two response-only actions are registered once (removed when the last entry unloads): `ciaowarm.get_boiler_daily_stats` (`metric` gas/electric/dhw_water, `start_time`/`end_time`, optional `boiler_id` — required and validated via `_select_boiler` when multiple boilers) and `ciaowarm.get_boiler_monthly_stats` (`metric`, `year`, optional `boiler_id`), defined in `services.yaml`.
2. `XiaowoCoordinator._async_update_data` polls the same device-info endpoint and calls `device.update(payload)` on the plain data-model objects; failures raise `UpdateFailed`, which flips every entity to unavailable until the next successful poll. Temperature fields listed in `ZERO_GLITCH_FIELDS` (target-temp setpoints + thermostat `room_temp`/`room_temp_correct`; 0 is never a plausible value for any of them, regardless of the cloud's online flag) that come back 0 (a transient cloud glitch while the device↔cloud link flaps) are replaced with the previous poll's value before log-compare/update, so entities don't flicker to 0℃ and no fake logbook entries are written; the log functions also skip entries where either side is 0. Additionally, when *all* fields in `BOILER_WHOLE_ZERO_FIELDS` (boiler setpoints, water temps, water pressure) come back 0 in the same poll — an observed whole-payload cloud glitch — those measurements are held at their previous values too; a zero appearing on its own (e.g. real low pressure) is still shown as-is, and non-numeric fields (online flag, switches, fault code) always update.
3. All entities (in `sensor.py` / `number.py` / `switch.py` / `climate.py`) extend `base.py:XiaowoEntity(CoordinatorEntity)` and read fields live off the shared data-model object via properties — no per-entity `async_update`. `available` = (coordinator success OR a failure streak below `UNAVAILABLE_AFTER_FAILURES`, a ~5-minute grace window so brief network blips keep entities available with stale data) AND the device's `online` property.
4. Writes go through `base.py:XiaowoEntity._send_command`, a PUT (form-encoded `data=`) of `{phone, gateway_id, thermostat_id, boiler_id, option_key, option_value}` using the shared `async_get_clientsession` session with a 10 s timeout. Failure raises `HomeAssistantError` (shown in the UI). Every target-temperature write (all `number.py` entities and `climate.py`) first goes through `base.py:XiaowoEntity._validate_temperature`, which accepts only integers within the entity's declared range and otherwise raises `ServiceValidationError` without sending anything. Handlers do **not** write back to the device model or call `async_write_ha_state` — entity state and logbook entries always come from the next coordinator poll (≤ 20 s), for both HA- and app-originated changes. Because climate presets (`work_mode`) are entity *attributes* (the logbook only narrates state values, not attribute changes), `XiaowoCoordinator._log_thermostat_changes` compares the shared model against each new payload before `device.update()` and injects Chinese logbook entries via `logbook.async_log_entry` for poll-confirmed mode switches. Switch/number entity state changes narrate natively and are deliberately not duplicated.

### Control entities

- `climate.py` — one per thermostat (`xiaowo.t{id}Thermostat_climate`). Presets are the Chinese values 离家/居家/睡眠 (shared with the coordinator's logbook messages via `WORK_MODE_LABELS` in `const.py`, matching the vendor app) mapping to `work_mode` 0/1/2; setting the target temperature writes the setpoint of the *current* mode. Each mode's setpoint is additionally exposed as a standalone `number.py` entity, so any mode's temperature can be adjusted without switching presets.
- Boiler control (since v0.2.6 the water_heater entity is gone): `switch.py` exposes `switch_ctrl`(23, 壁挂炉总开关 — whole-boiler power incl. heating) and `season_ctrl`(22, 地暖开关 — on = 冬季/off = 夏季) as boolean switches, and `number.py` exposes `heating_trg_temp`(33, 30–60℃) / `dhw_trg_temp`(7, 30–60℃) as integer-step numbers; the 33 interlock with `auto_ctrl` still raises `HomeAssistantError`.
- `switch.py` — binary flags: boiler `switch_ctrl`/`season_ctrl`/`auto_ctrl`(27)/`dhw_preheat_status`(10, conditional on `dhw_preheat_enable`) and ext `ext_auto_ctrl`(157)/`ch_enable`(160)/`dhw_enable`(161). Boiler flags are booleans, ext flags `1`/`0`.
- `sensor.py` also hosts two read-only entity families beyond the per-field sensors:
  - Manifold entities: the manifold device `m{manifold_id}` carries three manifold-level sensors (gateway/id/online); each wired valve additionally gets its own sub-device `v{manifold_id}_{valve_id}` (named `1号阀`, model `valve`, `via_device`-linked to the manifold) hosting five `XiaowoValveSensor` entities (回水温度/开度/在线状态/故障码/关联温控器) with `has_entity_name` enabled so friendly names render as 「1号阀 回水温度」. Unwired slots (`valve_online` false, `max_step` 0, `th_id` ≤ 0) are skipped via `XiaowoValve.configured`. Valve temp/opening return `None` while that valve is offline; the linked thermostat name is its own sensor (`valve.thermostat_name`, refreshed by `_link_valve_thermostat_names` each poll); attributes carry the step details and `th_id`.
  - Boiler statistics sensors on device `b{boiler_id}` (`XiaowoBoilerStatsSensor`, 2 per metric): 今日X/本月X for gas (m³, `GAS`), electricity (kWh, `ENERGY`), DHW water (L, `WATER`), all `TOTAL_INCREASING` so the "today" series feeds the HA Energy dashboard. `available` ignores boiler `online` (cloud stats outlive boiler offline); attributes carry the 30-day `daily` and current-year `monthly` lists for chart cards.
- Third-party (ext) boilers have no climate entity — they use number/switch only.

### Data model (`const.py`)

`XiaowoThermostat`, `XiaowoBoiler`, `XiaowoExtBoiler`, `XiaowoManifold` (all subclassing `XiaowoDevice`) are plain field-bag classes mirroring the JSON payload; `update()` re-assigns every field (`XiaowoManifold.update` updates its `XiaowoValve` children in place). `XiaowoBoilerStats` holds per-metric daily/monthly series with zero-padding for dates the cloud omits. `BOILER_STATS_METRICS` maps each metric (gas/electric/dhw_water) to its day/month API path, JSON field, unit and Chinese label — add a new stats endpoint there and the coordinator/services/stats sensors pick it up. Platform files dispatch on `isinstance(device, ...)`.

Device IDs and unique IDs:
- Device registry identifier / `device_id` prefixes: gateway `g{gateway_id}` (parent device, no entities), thermostat `t{thermostat_id}`, boiler `b{boiler_id}`, third-party boiler `e{gateway_id}`, manifold `m{manifold_id}`, valve `v{manifold_id}_{valve_id}` (wired slots only; empty slots are skipped). The per-device entries are created `via_device`-linked so device pages cross-link: valves → manifold → gateway (three-level hierarchy, gateway page lists everything); the `via_device` identifier-tuple form is removed in HA 2027.8 (migrate to `via_device_id` then).
- Entity unique_id = `xiaowo.{device_id}{object_id}` where `object_id` is the first element of the platform's `OPTIONS` dict entry (e.g. `Thermostat_room_temp`). Manifold valve sensors keep the `m{manifold_id}`-based object_id part (`Valve_{valve_id}_{object_id}`, e.g. `xiaowo.m95Valve_3_open_percent`) for lossless migration even though they now belong to the valve device; boiler stats sensors use `Boiler_{today|month}_{metric}` (e.g. `xiaowo.b10007Boiler_today_gas`).

### Cloud `option_key` codes

Writable parameters are identified by numeric API codes. They live as magic numbers in the platform files — the last element of each `OPTIONS` entry, then again in the `option_key == N` branches of the set/turn-on handlers. Keys 14/15/16/17 (thermostat) are written by `climate.py`; the rest by `number.py`/`switch.py`:

| key | parameter | key | parameter |
|-----|-----------|-----|-----------|
| 7 | boiler dhw_trg_temp (number) | 23 | boiler switch_ctrl (switch) |
| 10 | boiler dhw_preheat_status (switch) | 27 | boiler auto_ctrl (switch) |
| 14/15/16 | thermostat trg_temp_leave/home/sleep (climate + number) | 33 | boiler heating_trg_temp (number) |
| 17 | thermostat work_mode (climate) | 157 | ext auto_ctrl (switch) |
| 22 | boiler season_ctrl (switch) | 160/161 | ext ch_enable / dhw_enable (switch) |
| 163 | ext dhw_setpoint | 162 | ext ch_setpoint |

Interlock rule enforced client-side: heating-water target temp (`option_key` 33 and 162) raises `HomeAssistantError` while the corresponding auto-control flag (`auto_ctrl` / `ext_auto_ctrl`) is enabled.

### Adding or changing a supported parameter

Touches several files in lockstep — keep them in sync:
1. `const.py` — add the field to the data-model class's `__init__` **and** `update()` (use `.get()` so missing keys become `None`).
2. The platform file's `OPTIONS` dict (name/label/icon/unit, plus min/max/option_key for `number`, option_key for `switch`).
3. That platform's `async_setup_entry` (instantiate the entity) and the property that reads the field (entities have no `async_update`).
4. If writable: the set/turn-on handler sends the command only — no local write-back; state returns with the next poll. Temperature setpoints must be obtained from `self._validate_temperature(...)` (integer + range check), never from a bare `int(value)`. If the field is an attribute-only change the logbook can't narrate (climate presets), also add it to the mode logging in `_log_thermostat_changes` in `__init__.py` so the coordinator logs poll-confirmed changes.
5. `README.md` — it documents every supported parameter in bilingual tables (Chinese first, then English); update both halves.

## Conventions

- User-facing strings (entity names, option labels like `开机`/`离家模式`) and log messages are in Chinese; keep new ones consistent with the existing style.
- Commit messages are written in Chinese.
- `manifest.json` `version` is bumped per release (currently `v0.2.6-beta.3`); `hacs.json` pins the minimum HA version (`2025.12` — required for climate `native_*` temperature properties and enum sensors). Releases are documented in `CHANGELOG.md`.
- Target temperatures are integer-only ("精确到个位数"): HA core validates min/max for `number.set_value` but never rounds to the step, and validates nothing for `climate.set_temperature`, so the integration rejects fractional/out-of-range input itself (`_validate_temperature`) instead of truncating; number entities pin `NumberMode.SLIDER` so the UI can only pick integers.
- Stale entity cleanup (`STALE_ENTITY_SUFFIXES`, `LEGACY_SELECT_SUFFIXES`, `_async_remove_stale_entities`): the HA entity registry is keyed by (domain, platform, unique_id) and, since 2025.12, remembers removed entries and restores name/area/icon/entity_id when the same key is re-created — so remove-then-re-create of a live entity is harmless but pointless. Therefore never list suffixes of entities the integration still provides; list only abandoned unique_ids, and for the v0.1.x `select.*` controls that became `switch.*` (not adopted, different domain) clean up with the domain restricted to `select`.
- The boiler `flame_status` cloud field is **inverted**: truthy = 无火 (no flame), while ext-boiler `flame` uses 1 = 有火. The mapping in `sensor.py` is correct as-is — don't "fix" it.
- The manifold valve `crt_step` field is effectively a **closure** count (bigger = more closed): `XiaowoValve.open_percent` therefore computes `100 − crt_step/max_step`, clamped to 0–100 (confirmed on-site during 2026-12-13 hydronic balancing) — don't "fix" it back to the forward ratio.
- Some API values are integers scaled by 10 (only `room_temp`, `room_temp_correct`, `water_pressure_value` are divided by 10 for display; boiler/ext water temps are not); ext-boiler flags come as `1`/`0` while boiler flags are booleans. Match the existing conversion per device type.
