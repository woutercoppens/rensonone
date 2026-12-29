"""Constants for the Renson One integration."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.const import Platform

NAME = "Renson One"
ATTR_MANUFACTURER = "OpenMotics"
DOMAIN = "rensonone"
VERSION = "0.1.0"

NOT_IN_USE = "NOT_IN_USE"

# The state of a light is refreshed every 30 seconds (more or less).
# Setting the interval between updates to 30 seconds was just a little bit
# to late. 28 seconds is better.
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
PRESET_VACATION = "vacantion"

# Configuration
CONF_INSTALLATION_ID = "installation_id"

DEFAULT_NAME = DOMAIN

# Cloud API (formerly api/const.py)
CLOUD_BASE_URL = "https://api.openmotics.com/api"
CLOUD_API_VERSION = "v1.1"

CLOUD_SCOPE = (
    "https://rensonpublic.onmicrosoft.com/eb3ae9c8-806f-4cd5-8b93-737cbf34138d/.default"
)

CLOUD_API_URL = f"{CLOUD_BASE_URL}/{CLOUD_API_VERSION}"

OAUTH2_TOKEN = "https://rensonpublic.b2clogin.com/rensonpublic.onmicrosoft.com/b2c_1a_smart_hrd_si_r1/oauth2/v2.0/token"  # nosec
