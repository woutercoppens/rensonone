"""Tests for the scene platform (group actions)."""

from __future__ import annotations

from typing import Any

from conftest import FakeCoordinator, collect_entities, make_entry
from homeassistant.core import HomeAssistant

from custom_components.rensonone import scene as scene_platform
from custom_components.rensonone.api.models import GroupAction


async def setup_scenes(
    hass: HomeAssistant,
    data: dict[str, list[Any]],
) -> tuple[list[Any], FakeCoordinator]:
    coordinator = FakeCoordinator(data)
    entry = make_entry(hass, coordinator)
    added, callback = collect_entities()
    await scene_platform.async_setup_entry(hass, entry, callback)
    return added, coordinator


async def test_setup_entry_creates_named_scenes(hass: HomeAssistant) -> None:
    added, _ = await setup_scenes(
        hass,
        {
            "groupactions": [
                GroupAction.from_dict({"id": 1, "name": "Evening"}),
                GroupAction.from_dict({"id": 2, "name": "NOT_IN_USE"}),
                GroupAction.from_dict({"id": 3}),
            ],
        },
    )

    assert [entity.device_id for entity in added] == [1]


async def test_setup_entry_without_scenes_adds_nothing(hass: HomeAssistant) -> None:
    added, _ = await setup_scenes(hass, {"groupactions": []})

    assert added == []


async def test_activate_triggers_groupaction_on_client(hass: HomeAssistant) -> None:
    added, coordinator = await setup_scenes(
        hass,
        {"groupactions": [GroupAction.from_dict({"id": 1, "name": "Evening"})]},
    )

    await added[0].async_activate()

    coordinator.omclient.trigger_groupaction.assert_awaited_once_with(1)
