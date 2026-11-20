"""Merge stored casts with live events for one configured server."""

import asyncio
import json
import re
from collections import OrderedDict
from collections.abc import Callable
from datetime import datetime
from typing import Any

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo

from .client import ApiError, Instance, PyPotterClient
from .const import DOMAIN, HISTORY_LIMIT

SPELL_NAME = re.compile(r"[a-z][a-z0-9_]{0,47}")
MAX_SEEN = 2048


def is_spell(value: object) -> bool:
    return isinstance(value, str) and value != "mistakes" and bool(SPELL_NAME.fullmatch(value))


def read_cast(data: Any) -> dict:
    """Validate a JSON cast before displaying it or firing an automation."""
    if not isinstance(data, dict):
        raise TypeError("Expected a cast object")
    cast_id = data.get("id")
    spell = data.get("spell")
    confidence = data.get("confidence")
    source = data.get("source")
    timestamp = data.get("created_at")
    if (
        type(cast_id) is not int
        or cast_id <= 0
        or not is_spell(spell)
        or (
            confidence is not None
            and (type(confidence) not in (int, float) or not 0 <= confidence <= 1)
        )
        or not isinstance(source, str)
        or not 0 < len(source) <= 32
        or not isinstance(timestamp, str)
        or len(timestamp) > 40
        or datetime.fromisoformat(timestamp).tzinfo is None
    ):
        raise ValueError("Invalid cast")
    return {
        "id": cast_id,
        "spell": spell,
        "confidence": confidence,
        "source": source,
        "created_at": timestamp,
    }


class Runtime:
    """Store per-entry MQTT status and a bounded history cache."""

    def __init__(self, client: PyPotterClient, instance: Instance) -> None:
        self.client = client
        self.instance = instance
        self.spells: list[str] = []
        self.history: list[dict] = []
        self.api_online = False
        self.broker_online = False
        self.publisher_online = False
        self._seen: OrderedDict[int, None] = OrderedDict()
        self._listeners: list[Callable[[dict | None], None]] = []
        self._refresh_lock = asyncio.Lock()

    @property
    def mqtt_online(self) -> bool:
        return self.broker_online and self.publisher_online

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self.instance.instance_id)},
            manufacturer="PyPotter",
            name="PyPotter",
            model="IR wand gesture recognizer",
        )

    @callback
    def subscribe(self, listener: Callable[[dict | None], None]) -> Callable[[], None]:
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    @callback
    def notify(self, cast: dict | None = None) -> None:
        for listener in tuple(self._listeners):
            listener(cast)

    @callback
    def set_broker_online(self, online: bool) -> None:
        self.broker_online = online
        if not online:
            self.publisher_online = False
        self.notify()

    @callback
    def set_publisher_online(self, online: bool) -> None:
        self.publisher_online = online
        self.notify()

    @callback
    def receive_cast(self, payload: str | bytes, *, retained: bool) -> None:
        if retained or len(payload) > 4096:
            return
        try:
            cast = read_cast(json.loads(payload))
        except (ValueError, TypeError):
            return
        cast_id = cast["id"]
        if cast_id in self._seen:
            return
        self._seen[cast_id] = None
        if len(self._seen) > MAX_SEEN:
            self._seen.popitem(last=False)
        self.add_spell(cast["spell"])
        self.merge_history([cast])
        self.notify(cast)

    @callback
    def add_spell(self, spell: str) -> None:
        if is_spell(spell) and spell not in self.spells:
            self.spells = sorted([*self.spells, spell])

    @callback
    def merge_history(self, casts: list[dict]) -> None:
        by_id = {cast["id"]: cast for cast in self.history}
        by_id.update((cast["id"], cast) for cast in casts)
        self.history = sorted(
            by_id.values(),
            key=lambda cast: (datetime.fromisoformat(cast["created_at"]), cast["id"]),
            reverse=True,
        )[:HISTORY_LIMIT]

    async def refresh(self, _now: datetime | None = None) -> None:
        async with self._refresh_lock:
            try:
                spells, history = await asyncio.gather(
                    self.client.request("GET", "spells"),
                    self.client.request("GET", f"recognitions?limit={HISTORY_LIMIT}"),
                )
                if not isinstance(spells, list) or not all(is_spell(spell) for spell in spells):
                    raise ValueError("Invalid spell catalog")
                casts = [read_cast(cast) for cast in history["items"]]
            except (ApiError, KeyError, TypeError, ValueError):
                self.api_online = False
            else:
                self.api_online = True
                self.spells = sorted(set(self.spells).union(spells))
                self.merge_history(casts)
            self.notify()
