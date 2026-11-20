"""Native per-spell events for Home Assistant automations."""

from homeassistant.components.event import EventEntity
from homeassistant.core import callback

from .runtime import Runtime


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([SpellCast(entry.runtime_data)])


class SpellCast(EventEntity):
    """A live cast, with the trained spell as its event type."""

    _attr_has_entity_name = True
    _attr_translation_key = "spell_cast"
    _attr_icon = "mdi:auto-fix"
    _attr_should_poll = False

    def __init__(self, runtime: Runtime) -> None:
        self.runtime = runtime
        self._attr_unique_id = f"{runtime.instance.instance_id}_spell_cast"
        self._attr_device_info = runtime.device_info
        self._attr_event_types = runtime.spells

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.runtime.subscribe(self._update))

    @callback
    def _update(self, cast: dict | None) -> None:
        self._attr_event_types = self.runtime.spells
        if cast is not None:
            self._trigger_event(
                cast["spell"],
                {
                    "recognition_id": cast["id"],
                    "confidence": cast["confidence"],
                    "source": cast["source"],
                    "created_at": cast["created_at"],
                },
            )
        self.async_write_ha_state()
