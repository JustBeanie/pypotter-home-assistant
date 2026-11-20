"""Connect Home Assistant to PyPotter."""

from datetime import timedelta
from pathlib import Path

from homeassistant.components import mqtt
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_API_TOKEN, CONF_URL, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval

from .client import Instance, PyPotterClient
from .runtime import Runtime
from .views import InstancesView, PyPotterView

PLATFORMS = [Platform.BINARY_SENSOR, Platform.EVENT]


async def async_setup(hass: HomeAssistant, _config: dict) -> bool:
    """Register card endpoints and serve the installed bundle."""
    hass.http.register_view(InstancesView())
    hass.http.register_view(PyPotterView())
    await hass.http.async_register_static_paths(
        [
            StaticPathConfig(
                "/pypotter/pypotter-cards.js",
                str(Path(__file__).parent / "pypotter-cards.js"),
                False,
            )
        ]
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry[Runtime]) -> bool:
    """Set up entities, MQTT subscriptions, and HTTP history refresh."""
    if not await mqtt.async_wait_for_mqtt_client(hass):
        raise ConfigEntryNotReady("Set up Home Assistant's MQTT integration first")
    instance = Instance.from_payload(entry.data)
    client = PyPotterClient(
        async_get_clientsession(hass), entry.data[CONF_URL], entry.data[CONF_API_TOKEN]
    )
    runtime = entry.runtime_data = Runtime(client, instance)
    runtime.set_broker_online(mqtt.is_connected(hass))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    @callback
    def connect_changed(online: bool) -> None:
        runtime.set_broker_online(online)

    @callback
    def availability(message: mqtt.ReceiveMessage) -> None:
        online = message.payload == "online"
        changed = online != runtime.publisher_online
        runtime.set_publisher_online(online)
        if online and changed:
            entry.async_create_background_task(
                hass, runtime.refresh(), "Refresh PyPotter after reconnect"
            )

    @callback
    def cast(message: mqtt.ReceiveMessage) -> None:
        runtime.receive_cast(message.payload, retained=message.retain)

    entry.async_on_unload(mqtt.async_subscribe_connection_status(hass, connect_changed))
    entry.async_on_unload(
        await mqtt.async_subscribe(hass, f"{instance.topic_prefix}/status", availability, qos=1)
    )
    entry.async_on_unload(
        await mqtt.async_subscribe(hass, f"{instance.topic_prefix}/events", cast, qos=1)
    )
    entry.async_on_unload(async_track_time_interval(hass, runtime.refresh, timedelta(seconds=60)))
    entry.async_create_background_task(hass, runtime.refresh(), "Load PyPotter history")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry[Runtime]) -> bool:
    """Unload the entities and remove entry subscriptions."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
