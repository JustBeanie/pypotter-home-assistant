"""PyPotter MQTT connection status."""

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import callback

from .runtime import Runtime


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Connection(entry.runtime_data)])


class Connection(BinarySensorEntity):
    """Show whether both Home Assistant and PyPotter can reach the broker."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_has_entity_name = True
    _attr_translation_key = "connection"
    _attr_should_poll = False

    def __init__(self, runtime: Runtime) -> None:
        self.runtime = runtime
        self._attr_unique_id = f"{runtime.instance.instance_id}_connection"
        self._attr_device_info = runtime.device_info

    @property
    def is_on(self) -> bool:
        return self.runtime.mqtt_online

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.runtime.subscribe(self._update))

    @callback
    def _update(self, _cast: dict | None) -> None:
        self.async_write_ha_state()
