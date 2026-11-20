"""Authenticate dashboard requests as the Home Assistant user."""

import asyncio
import json

from aiohttp import web
from homeassistant.auth.permissions.const import POLICY_CONTROL, POLICY_READ
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.http import KEY_HASS, HomeAssistantView

from .client import ApiError
from .const import DOMAIN
from .runtime import Runtime, read_cast


def _event_id(hass, runtime: Runtime) -> str | None:
    return er.async_get(hass).async_get_entity_id(
        "event", DOMAIN, f"{runtime.instance.instance_id}_spell_cast"
    )


class InstancesView(HomeAssistantView):
    """List the configured instances available to the card editor."""

    url = "/api/pypotter/instances"
    name = "api:pypotter:instances"

    async def get(self, request: web.Request) -> web.Response:
        hass = request.app[KEY_HASS]
        user = request["hass_user"]
        instances = []
        for entry in hass.config_entries.async_loaded_entries(DOMAIN):
            if (entity_id := _event_id(hass, entry.runtime_data)) and user.permissions.check_entity(
                entity_id, POLICY_READ
            ):
                instances.append({"id": entry.entry_id, "name": entry.title})
        return self.json({"instances": instances})


class PyPotterView(HomeAssistantView):
    """Serve a snapshot and proxy authorized operations to a paired server."""

    url = "/api/pypotter/{entry_id}/{operation:snapshot|cast|train}"
    name = "api:pypotter:entry"

    def _entry(self, request: web.Request, entry_id: str) -> tuple[Runtime, str]:
        hass = request.app[KEY_HASS]
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain != DOMAIN:
            raise web.HTTPNotFound()
        runtime = getattr(entry, "runtime_data", None)
        if not isinstance(runtime, Runtime) or not (entity_id := _event_id(hass, runtime)):
            raise web.HTTPServiceUnavailable(reason="PyPotter is still loading.")
        if not request["hass_user"].permissions.check_entity(entity_id, POLICY_READ):
            raise web.HTTPForbidden()
        return runtime, entity_id

    async def get(self, request: web.Request, entry_id: str, operation: str) -> web.Response:
        if operation != "snapshot":
            raise web.HTTPMethodNotAllowed("GET", ["POST"])
        runtime, event_entity_id = self._entry(request, entry_id)
        hass = request.app[KEY_HASS]
        user = request["hass_user"]
        connection_id = er.async_get(hass).async_get_entity_id(
            "binary_sensor", DOMAIN, f"{runtime.instance.instance_id}_connection"
        )
        if connection_id and not user.permissions.check_entity(connection_id, POLICY_READ):
            connection_id = None
        return self.json(
            {
                "spells": runtime.spells,
                "history": runtime.history,
                "api_online": runtime.api_online,
                "mqtt_online": runtime.mqtt_online,
                "event_entity_id": event_entity_id,
                "connection_entity_id": connection_id,
                "can_cast": user.permissions.check_entity(event_entity_id, POLICY_CONTROL),
                "can_train": user.is_admin,
                "max_image_bytes": runtime.instance.max_image_bytes,
                "max_request_body_bytes": runtime.instance.max_request_body_bytes,
            }
        )

    async def post(self, request: web.Request, entry_id: str, operation: str) -> web.Response:
        if operation == "snapshot":
            raise web.HTTPMethodNotAllowed("POST", ["GET"])
        runtime, event_entity_id = self._entry(request, entry_id)
        user = request["hass_user"]
        if operation == "train":
            authorized = user.is_admin
        else:
            authorized = user.permissions.check_entity(event_entity_id, POLICY_CONTROL)
        if not authorized:
            raise web.HTTPForbidden()
        try:
            payload = await self._read_payload(request, runtime, operation)
            if operation == "train":
                result = await runtime.client.request("POST", "spells/train", payload)
                runtime.add_spell(result["spell"])
            else:
                result = read_cast(await runtime.client.request("POST", "recognitions", payload))
                runtime.merge_history([result])
        except ApiError as err:
            if err.status in {401, 502}:
                runtime.api_online = False
                runtime.notify()
            return self.json_message(str(err), status_code=502 if err.status == 401 else err.status)
        except (KeyError, TypeError, ValueError):
            return self.json_message("PyPotter returned an unexpected response.", status_code=502)
        runtime.api_online = True
        runtime.notify()
        return self.json(result, status_code=201)

    async def _read_payload(self, request: web.Request, runtime: Runtime, operation: str) -> dict:
        limit = runtime.instance.max_request_body_bytes
        if request.content_length is not None and request.content_length > limit:
            raise ApiError(413, "Choose smaller images and try again.")
        body = bytearray()
        try:
            async with asyncio.timeout(15):
                async for chunk in request.content.iter_chunked(64 * 1024):
                    if len(body) + len(chunk) > limit:
                        raise ApiError(413, "Choose smaller images and try again.")
                    body.extend(chunk)
        except TimeoutError as err:
            raise ApiError(408, "The upload timed out. Try again.") from err
        try:
            payload = json.loads(body)
        except ValueError as err:
            raise ApiError(400, "Invalid request.") from err
        if isinstance(payload, dict):
            if (
                operation == "cast"
                and set(payload) in ({"spell"}, {"image_base64"})
                and isinstance(next(iter(payload.values())), str)
            ):
                return payload
            if operation == "train" and set(payload) == {"name", "images"}:
                images = payload["images"]
                if (
                    isinstance(payload["name"], str)
                    and isinstance(images, list)
                    and 1 <= len(images) <= 5
                    and all(isinstance(image, str) for image in images)
                ):
                    return payload
        raise ApiError(400, "Choose a spell or supply valid gesture images.")
