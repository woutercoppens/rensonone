"""Tests for the Renson One diagnostics platform."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

from homeassistant.const import CONF_CLIENT_ID, CONF_CLIENT_SECRET
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.rensonone.api.models import Light, Sensor
from custom_components.rensonone.const import CONF_INSTALLATION_ID, DOMAIN
from custom_components.rensonone.diagnostics import (
    async_get_config_entry_diagnostics,
)


async def test_diagnostics_redacts_token_and_serializes_coordinator_data(
    hass: HomeAssistant,
) -> None:
    """The token is redacted; coordinator devices become plain dicts."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={
            CONF_CLIENT_ID: "client-id",
            CONF_CLIENT_SECRET: "super-secret",
            "token": {
                "access_token": "secret-access",
                "refresh_token": "secret-refresh",
                "expires_in": 3600,
                "expires_at": 9999999999,
            },
            CONF_INSTALLATION_ID: 42,
        },
    )
    entry.add_to_hass(hass)
    entry.runtime_data = SimpleNamespace(  # type: ignore[attr-defined]
        coordinator=SimpleNamespace(
            last_update_success=True,
            data={
                "lights": [
                    Light.from_json(
                        b'{"id": 1, "name": "Lamp", '
                        b'"status": {"on": true, "value": 80}}',
                    ),
                ],
                "sensors": [
                    Sensor.from_json(
                        b'{"id": 2, "name": "Temp", '
                        b'"physical_quantity": "TEMPERATURE", '
                        b'"status": {"temperature": 21.5}}',
                    ),
                ],
            },
        ),
    )

    diagnostics: dict[str, Any] = await async_get_config_entry_diagnostics(
        hass,
        entry,  # type: ignore[arg-type]
    )

    # JSON-safe (the diagnostics component dumps the result with json).
    json.dumps(diagnostics)

    entry_data = diagnostics["config_entry_data"]
    assert entry_data["token"] == "**REDACTED**"
    assert entry_data[CONF_CLIENT_SECRET] == "**REDACTED**"
    assert "secret-access" not in json.dumps(diagnostics)
    assert "secret-refresh" not in json.dumps(diagnostics)
    assert "super-secret" not in json.dumps(diagnostics)
    # Non-sensitive entry data stays visible for debugging.
    assert entry_data[CONF_CLIENT_ID] == "client-id"
    assert entry_data[CONF_INSTALLATION_ID] == 42

    assert diagnostics["last_update_success"] is True
    lights = diagnostics["coordinator_data"]["lights"]
    assert lights == [
        {
            "id": 1,
            "name": "Lamp",
            "capabilities": None,
            "status": {"on": True, "value": 80},
        },
    ]
    sensors = diagnostics["coordinator_data"]["sensors"]
    assert sensors[0]["status"]["temperature"] == 21.5
    assert sensors[0]["physical_quantity"] == "TEMPERATURE"


async def test_diagnostics_handles_missing_coordinator_data(
    hass: HomeAssistant,
) -> None:
    """Before the first refresh, coordinator.data is None — report empty."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_INSTALLATION_ID: 42, "token": {"access_token": "x"}},
    )
    entry.add_to_hass(hass)
    entry.runtime_data = SimpleNamespace(  # type: ignore[attr-defined]
        coordinator=SimpleNamespace(last_update_success=False, data=None),
    )

    diagnostics: dict[str, Any] = await async_get_config_entry_diagnostics(
        hass,
        entry,  # type: ignore[arg-type]
    )

    assert diagnostics["coordinator_data"] == {}
    assert diagnostics["last_update_success"] is False
    assert diagnostics["config_entry_data"]["token"] == "**REDACTED**"
