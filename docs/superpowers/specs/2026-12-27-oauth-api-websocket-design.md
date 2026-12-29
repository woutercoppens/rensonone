# Renson One: OAuth modernization, `api/` simplification, cloud WebSocket

Date: 2026-12-27. Scope: `custom_components/rensonone/` (domain `rensonone`,
cloud-only OpenMotics API, HA 2026.12.2+). Decisions were made with the user
after an audit of this repo and of `rensongroup/pyhaopenmotics`,
`rensongroup/home-assistant`, `tmds/hass-renson-smartliving`, and HA Core
`2026.12.2`.

## Goals

1. OAuth that follows current HA Core practice, keeping multi-entry support
   with distinct credentials per entry.
2. `api/` reduced to the code actually used, with the same error handling,
   token refresh, and type safety.
3. Real-time push updates over the cloud WebSocket, with polling retained as
   fallback.
4. A test suite (none exists today) covering the client, WebSocket client,
   OAuth implementation, and config flow.

## Non-goals

- Local gateway support (explicitly out; this integration is cloud-only).
- Dropping the 30 s poll (WS is an accelerator until the protocol is
  live-verified).
- Ventilation/energy/input platforms (no platform uses them; the API surface
  is removed, not hidden).

## Constraints

- Zero third-party runtime dependencies beyond `aiohttp`, `mashumaro`,
  `orjson`, `yarl` (already in the manifest).
- `installation_id` is an API-scoping parameter only. Verified against all
  three reference repos: it is never sent in the token request; it appears
  only in resource URL paths and (in dead code) the WS subscription payload.
- The cloud WS wire protocol has never been exercised by anyone (all client
  code in `pyhaopenmotics` is commented out). Endpoint and auth method are
  verified from live helpers; subscription payload and message envelope are
  assumptions, flagged below.

## Approaches considered

### Task 1 — OAuth

**A. Modernize the custom implementation.** Keep per-entry credentials; replace
the `LocalOAuth2Implementation` subclass with an `AbstractOAuth2BaseImplementation`
subclass issuing `client_credentials` via `oauth2.client_auth` +
`oauth2.async_token_request`; plain `ConfigFlow` form for
`client_id`/`client_secret` → validate → installation picker.

**B. `application_credentials` (chosen).** Credentials live in the
`application_credentials` store (admin UI), selected via
`async_step_pick_implementation`. The integration provides an
`application_credentials` platform whose `async_get_auth_implementation`
returns a custom `AbstractOAuth2BaseImplementation` subclass (no base class
provides `client_credentials`). The flow subclasses
`AbstractOAuth2BaseFlowHandler`, overrides `async_step_auth` to fetch a token
directly (no redirect), then shows the installation picker; entry data is
`{auth_implementation, token, installation_id}`. Runtime resolution via
`async_get_config_entry_implementation` + `OAuth2Session` (unchanged pattern).
Trade-offs: credentials must be entered in the Application Credentials UI
before adding the integration (worse first-run UX than A); credential edits
are global across entries bound to them; `auth_domain` collisions collapse
(last stored wins) — distinct credential sets need distinct item ids, which
the storage layer suggests as `rensonone.{client_id}`. Fallback to A if the
provider machinery blocks a non-redirect flow (it did not — verified against
HA 2026.12.2 source: `_async_step_auth_with` calls the abstract
`async_step_auth` with no arguments, and `async_oauth_create_entry` is
documented as overridable for extra steps).

### Task 2 — `api/` shape

**Flat client (chosen).** One `OpenMoticsCloud` with typed methods
(`get_outputs`, `turn_on_output`, `move_shutter_up`, …) over private
`_request`/`_get_list`/`_post` helpers. Resource-accessor dataclasses
(property → new object → method → `self._omcloud.get`) are indirection with
no behavior. **Prune (rejected).** Keeping accessors but deleting dead
modules/methods is a smaller diff but preserves the indirection the user
asked to remove.

### Task 3 — WebSocket

**Push into coordinator data (chosen).** New `api/websocket.py`:
`OpenMoticsCloudWebSocket` owns a `while True` reconnect loop (backoff 10 s →
300 s doubling, reset after a successful subscribe), refreshes the OAuth
token before every (re)connect, subscribes with the documented payload, and
invokes an `on_message` callback. The coordinator patches the matching model
in `coordinator.data` by `idx` and calls `async_set_updated_data` — entities
already re-read `coordinator.data[...][index]` on every property access, so
no platform changes. **Dispatcher-per-event (rejected).** The tmds pattern
(mutating coordinator dicts + dispatcher signals) is built for its
dict-state coordinator; this coordinator's list-of-models shape makes
`async_set_updated_data` simpler and sufficient.

## Task 1 — Design

- `oauth_impl.py`: `OpenMoticsOauth2Implementation(AbstractOAuth2BaseImplementation)`.
  Constructor `(hass, domain, client_id, client_secret, name)`.
  `_async_refresh_token` POSTs `grant_type=client_credentials` + `CLOUD_SCOPE`
  via `oauth2.client_auth` (default `client_secret_post`) and
  `oauth2.async_token_request`. The base wrapper adds `expires_at` and
  forces `int(expires_in)`; `OAuth2TokenRequestReauthError` (a
  `ConfigEntryAuthFailed` subclass) triggers reauth through `OAuth2Session`
  for free. `OAUTH2_AUTHORIZE` is removed — there is no authorize step.
- `application_credentials.py`: `async_get_auth_implementation(hass, auth_domain, credential)`
  returns the implementation above. No `async_get_authorization_server`
  (no authorize URL exists for this grant).
- `config_flow.py`: `RensonOneConfigFlow(AbstractOAuth2BaseFlowHandler, domain=DOMAIN)`,
  `_implementation_type = OpenMoticsOauth2Implementation`, `VERSION = 2`.
  `async_step_user` → inherited `async_step_pick_implementation`.
  `async_step_auth`: fetch token via `flow_impl.async_refresh_token({})`
  (abort `oauth_error` on failure); reauth → `async_oauth_create_entry` with
  the stored `installation_id`; otherwise fetch installations via a
  temporary `OpenMoticsCloud` and go to `async_step_installation`.
  `async_step_installation`: `probatio` form of available installations
  (excluding already-configured ones; abort `no_available_installation` if
  none). `async_oauth_create_entry` sets unique_id
  `rensonone-clouddev-{installation_id}`, handles `SOURCE_REAUTH` /
  `SOURCE_RECONFIGURE` via `async_update_reload_and_abort`, else
  `async_create_entry` titled with the installation name. Reauth and
  reconfigure re-enter through `async_step_pick_implementation` with the
  stored `auth_implementation` (Spotify pattern). Instance state
  (`_token`, `_installations`) initialized in `__init__` — no class-level
  mutable attributes.
- `__init__.py`: resolve via `async_get_config_entry_implementation`
  (`UnknownImplementationError` → `ConfigEntryAuthFailed`,
  `ImplementationUnavailableError` → `ConfigEntryNotReady`), then
  `OAuth2Session` + `async_ensure_token_valid` as today.
- `manifest.json`: add `"dependencies": ["application_credentials"]`.
  `iot_class` stays `cloud_polling` (polling retained).
- `strings.json` / `translations/en.json`: drop `cloud` / `reauth_cloud_confirm`
  steps; keep `installation` step (switch to `probatio`-compatible keys);
  abort reasons: `no_available_installation`, `cannot_connect` (installation
  fetch failure); `oauth_error` is a shared core reason.

## Task 2 — Design

Delete: `api/inputs.py`, `api/energy.py`, `api/ventilations.py`,
`api/models/input.py`, `api/models/energy.py`, `api/models/ventilation.py`,
and every `get_by_id`, `by_usage`, `scenes`, plus unused actions
(`shutters.change_relative_position/lock/unlock/preset/move_to_preset`,
`thermostats.set_mode/set_state`, `groups.set_mode`, `units.set_preset_config`,
`lights.toggle`).

`OpenMoticsCloud` gains flat methods preserving exact current behavior:

| Method | Endpoint | Notes |
|---|---|---|
| `get_installations()` | `GET /base/installations` | |
| `get_outputs()` | `GET .../outputs` | default `filter={"usage":"CONTROL"}` |
| `get_lights()` | `GET .../lights` | |
| `get_groupactions()` | `GET .../groupactions` | default CONTROL filter |
| `get_shutters()` | `GET .../shutters` | default CONTROL filter |
| `get_sensors()` | `GET .../sensors` | |
| `get_thermostat_groups()` | `GET .../thermostats/groups` | |
| `get_thermostat_units()` | `GET .../thermostats/units` | |
| `toggle_output(id)`, `turn_on_output(id, value=None)`, `turn_off_output(id=None)` | `POST .../outputs/...` | value clamped 0–100 |
| `turn_on_light(id, value=None)`, `turn_off_light(id=None)` | `POST .../lights/...` | |
| `trigger_groupaction(id)` | `POST .../groupactions/{id}/trigger` | |
| `move_shutter_up/down(id)`, `stop_shutter(id)`, `change_shutter_position(id, position)` | `POST .../shutters/{id}/...` | payload as dict (fixes the `json.dumps`-as-`json=` bug) |
| `set_thermostat_state(id, state)`, `set_thermostat_temperature(id, temperature)`, `set_thermostat_preset(id, preset)` | `POST .../thermostats/units/{id}/...` | |

Internals: `_installation_path(*parts)` builds
`/base/installations/{id}/...`; `_get_list(path, model, params=None)` returns
`list[model]` from `body["data"]`; `_post(path, payload=None)` returns the
raw response. `_request` keeps the per-request `token_refresh_method` call
(cheap `async_ensure_token_valid` expiry check) and the current exception
mapping. Drop: public `get`/`post`, `installation_id` setter,
`_obscure_payload`/`_obscure_headers` (August leftovers), the async
context-manager protocol and `close()` (the HA session is always shared).
`api/__init__.py` exports the client, exceptions, and models. Models are
unchanged (zombie-status hooks are load-bearing).

Call sites updated: coordinator (7 fetches), config_flow (installations),
climate, cover, light, scene, switch.

## Task 3 — Design

`api/websocket.py` — `OpenMoticsCloudWebSocket`:

- Constructor: `(session: aiohttp.ClientSession, token_provider: Callable[[], Awaitable[str]], installation_id: int, on_message: Callable[[dict], None])`.
- `run()`: `while True` loop. Before each attempt, `token = await token_provider()`
  (the coordinator's `async_ensure_token_valid` closure). Connect with
  `session.ws_connect(url, headers={"Sec-WebSocket-Protocol": f"authorization.bearer.{base64.b64encode(token.encode()).decode()}"}, heartbeat=30)`.
  On open, send `{"type": "ACTION", "data": {"action": "set_subscription", "types": [...], "installation_ids": installation_id}}`.
  Read loop: `TEXT` → `json.loads` → `on_message(msg)`; `CLOSE`/`ERROR` →
  break. `CancelledError` propagates; `finally` closes the connection.
  Backoff: `delay = min(delay * 2, 300)` starting at 10, reset to 10 after a
  successful subscribe; sleep `max(0, delay - elapsed)` on failure.
- Endpoint: `wss://api.openmotics.com/api/v1.1/ws/events` (derived from
  `CLOUD_API_URL` with `wss` scheme).

Coordinator: `async_start_websocket()` builds the client with the existing
token-refresh closure and an `_handle_websocket_message` handler, starts it
via `entry.async_create_task`; `async_stop_websocket()` cancels and awaits.
`async_setup_entry` starts it after `async_config_entry_first_refresh`;
`async_unload_entry` stops it before unloading platforms.

Event application (`_handle_websocket_message`): tolerant parse —
`type = msg.get("type") or msg.get("event")` (string form only),
`data = msg.get("data", {})`. Map `OUTPUT_CHANGE` → `outputs`,
`SHUTTER_CHANGE` → `shutters`, `SENSOR_CHANGE` → `sensors`,
`THERMOSTAT_CHANGE` → `thermostatunits`, `THERMOSTAT_GROUP_CHANGE` →
`thermostatgroups`. Find the model by `data["id"] == model.idx`; if
`data["status"]` is a dict, copy each key onto `model.status` when the
attribute exists. Then `self.async_set_updated_data(self.data)`. Unknown
types (incl. `INPUT_TRIGGER`, `VENTILATION_CHANGE` — no platforms) are
logged at debug and ignored. Raw messages logged at debug.

### Unverified assumptions (flagged, to confirm on first live test)

1. Subscription payload shape: `{"type": "ACTION", "data": {"action":
   "set_subscription", "types": [...], "installation_ids": <int>}}` — from
   fully commented-out `pyhaopenmotics` code. `installation_ids` as a bare
   int matches the only reference; a list is equally plausible.
2. Message envelope: commented dispatch checked `if "event" in message`;
   the local gateway uses `{"type", "data"}`. Parser accepts both.
3. Event payload shapes (`data.id`, `data.status`) mirror the local
   gateway; the cloud may nest differently.
4. The server must echo the `Sec-WebSocket-Protocol` subprotocol in the
   handshake; aiohttp does not enforce selection, so a mismatch degrades
   silently to "connected but no events" — debug logging of raw frames is
   the diagnostic.

## Verification

- `ruff check` + `ruff format` (this repo's formatter target; run with the
  venv's ruff 0.17.8, which is Python 3.14-correct).
- `pytest` with `pytest-homeassistant-custom-component`: client methods
  (mocked `aiohttp` session), WS client (mocked `ws_connect`: subscription
  payload, reconnect/backoff, token refresh, cancel), OAuth implementation
  (client_credentials request shape, `expires_at` normalization), config
  flow (pick → auth → installation → entry; reauth path).
- `mypy` over `custom_components/` (not previously installed; add to dev
  deps if it stays green).
- Import smoke test of every module.