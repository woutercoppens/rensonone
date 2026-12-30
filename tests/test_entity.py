"""Tests for the shared OpenMoticsEntity base class."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from conftest import FakeCoordinator

from custom_components.rensonone.api.models import Output
from custom_components.rensonone.entity import OpenMoticsEntity

if TYPE_CHECKING:
    from custom_components.rensonone.coordinator import (
        OpenMoticsCloudDataUpdateCoordinator,
    )


def make_output(idx: int = 1, name: str = "Lamp") -> Output:
    return Output.from_dict({"id": idx, "name": name, "type": "LIGHT"})


def make_entity(
    coordinator: FakeCoordinator,
    index: int,
    output: Output,
) -> OpenMoticsEntity:
    """Build an entity against the fake coordinator."""
    return OpenMoticsEntity(
        cast("OpenMoticsCloudDataUpdateCoordinator", coordinator),
        index,
        output,
        "light",
    )


def test_identity_properties() -> None:
    output = make_output()
    entity = make_entity(FakeCoordinator({}, install_id=42), 0, output)

    assert entity.unique_id == "42-1"
    assert entity.device_id == 1
    assert entity.install_id == 42
    assert entity.type == "light"
    assert entity.index == 0
    assert entity.name == "Lamp"
    assert entity.device is output
    assert entity.device_info is not None
    assert entity.device_info["identifiers"] == {("rensonone", "42-1")}


def test_refresh_device_returns_current_device_from_coordinator_data() -> None:
    data = {"outputs": [make_output()]}
    coordinator = FakeCoordinator(data)
    entity = make_entity(coordinator, 0, make_output())

    assert entity._refresh_device("outputs") is data["outputs"][0]
    assert entity.device is data["outputs"][0]


def test_refresh_device_missing_index_or_collection_returns_none() -> None:
    coordinator = FakeCoordinator({"outputs": [make_output()]})
    entity = make_entity(coordinator, 3, make_output())

    assert entity._refresh_device("outputs") is None
    assert entity.device is None
    assert entity._refresh_device("lights") is None


def test_refresh_device_without_coordinator_data_returns_none() -> None:
    coordinator = FakeCoordinator()
    entity = make_entity(coordinator, 0, make_output())

    assert entity._refresh_device("outputs") is None


def test_result_ok_only_for_dict_without_error() -> None:
    assert OpenMoticsEntity._result_ok({"_error": None}) is True
    assert OpenMoticsEntity._result_ok({"_error": "boom"}) is False
    assert OpenMoticsEntity._result_ok(None) is False
    assert OpenMoticsEntity._result_ok("ok") is False
    assert OpenMoticsEntity._result_ok({}) is True
