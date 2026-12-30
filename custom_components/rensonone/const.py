"""Constants for the Renson One integration."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.const import Platform

DOMAIN = "rensonone"

NOT_IN_USE = "NOT_IN_USE"

DEFAULT_SCAN_INTERVAL = timedelta(seconds=30)

PLATFORMS = [
    Platform.CLIMATE,
    Platform.SWITCH,
    Platform.COVER,
    Platform.LIGHT,
    Platform.SENSOR,
    Platform.SCENE,
]

PRESET_AUTO = "auto"
PRESET_PARTY = "party"
PRESET_MANUAL = "manual"
PRESET_VACATION = "vacation"

# Configuration
CONF_INSTALLATION_ID = "installation_id"

# Cloud API (formerly api/const.py)
CLOUD_BASE_URL = "https://api.openmotics.com/api"
CLOUD_API_VERSION = "v1.1"

CLOUD_SCOPE = (
    "https://rensonpublic.onmicrosoft.com/eb3ae9c8-806f-4cd5-8b93-737cbf34138d/.default"
)

CLOUD_API_URL = f"{CLOUD_BASE_URL}/{CLOUD_API_VERSION}"

OAUTH2_TOKEN = "https://rensonpublic.b2clogin.com/rensonpublic.onmicrosoft.com/b2c_1a_smart_hrd_si_r1/oauth2/v2.0/token"  # nosec
