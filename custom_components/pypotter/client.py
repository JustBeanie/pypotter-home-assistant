"""Client for the private PyPotter HTTP API."""

from dataclasses import dataclass
from urllib.parse import urlsplit

from aiohttp import ClientError, ClientSession, ClientTimeout

from .const import CONF_INSTANCE_ID, CONF_MAX_BODY, CONF_MAX_IMAGE, CONF_TOPIC_PREFIX

TIMEOUT = ClientTimeout(total=15, connect=4)


class ApiError(Exception):
    """A failure safe to surface to a Home Assistant user."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def normalize_url(value: str) -> str:
    """Allow HTTPS and HTTP on loopback."""
    address = value.strip().rstrip("/")
    endpoint = urlsplit(address)
    if (
        not endpoint.hostname
        or endpoint.username is not None
        or endpoint.password is not None
        or endpoint.query
        or endpoint.fragment
        or not (
            endpoint.scheme == "https"
            or (
                endpoint.scheme == "http" and endpoint.hostname in {"localhost", "127.0.0.1", "::1"}
            )
        )
    ):
        raise ValueError("Invalid PyPotter URL")
    # Accessing the port validates its syntax and range.
    _ = endpoint.port
    return address


@dataclass(frozen=True)
class Instance:
    """Identity and upload limits published by the paired server."""

    instance_id: str
    topic_prefix: str
    max_image_bytes: int
    max_request_body_bytes: int

    @classmethod
    def from_payload(cls, data: dict) -> "Instance":
        instance_id = data[CONF_INSTANCE_ID]
        prefix = data[CONF_TOPIC_PREFIX]
        max_image = data[CONF_MAX_IMAGE]
        max_body = data[CONF_MAX_BODY]
        if not prefix:
            raise ApiError(400, "Enable MQTT on the PyPotter server.")
        if (
            not isinstance(prefix, str)
            or len(prefix.encode()) > 65000
            or any(c in "#+" or ord(c) < 32 for c in prefix)
            or not isinstance(instance_id, str)
            or not instance_id
            or type(max_image) is not int
            or max_image <= 0
            or type(max_body) is not int
            or max_body <= 0
        ):
            raise ValueError("Invalid instance metadata")
        return cls(instance_id, prefix, max_image, max_body)

    def as_dict(self) -> dict:
        return {
            CONF_INSTANCE_ID: self.instance_id,
            CONF_TOPIC_PREFIX: self.topic_prefix,
            CONF_MAX_IMAGE: self.max_image_bytes,
            CONF_MAX_BODY: self.max_request_body_bytes,
        }


class PyPotterClient:
    """Wrap the fixed endpoints and keep credentials outside dashboard responses."""

    def __init__(self, session: ClientSession, url: str, token: str) -> None:
        self._session = session
        self._url = url
        self._headers = {"Authorization": f"Bearer {token}"}

    async def request(self, method: str, path: str, payload: dict | None = None):
        try:
            async with self._session.request(
                method,
                f"{self._url}/api/v1/{path}",
                headers=self._headers,
                json=payload,
                timeout=TIMEOUT,
                allow_redirects=False,
            ) as response:
                status = response.status
                if status in {401, 403}:
                    raise ApiError(401, "Check the PyPotter API token in the integration settings.")
                if status in {429, 503}:
                    raise ApiError(status, "PyPotter is busy. Try again shortly.")
                if status == 413:
                    raise ApiError(413, "Choose smaller images and try again.")
                if status in {400, 422}:
                    body = await response.json()
                    message = body.get("message") if isinstance(body, dict) else None
                    raise ApiError(status, message or "Check the spell and gesture images.")
                if not 200 <= status < 300:
                    raise ApiError(502, "PyPotter could not complete the request.")
                return await response.json()
        except (ClientError, TimeoutError, ValueError) as err:
            raise ApiError(502, "PyPotter is unavailable. Check the server connection.") from err

    async def instance(self) -> Instance:
        data = await self.request("GET", "instance")
        try:
            return Instance.from_payload(data)
        except (KeyError, TypeError, ValueError) as err:
            raise ApiError(
                502, "Update PyPotter to a version that supports this integration."
            ) from err
