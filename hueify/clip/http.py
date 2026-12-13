import re
import ssl
from collections.abc import Mapping
from typing import Any

import httpx2
from pydantic import BaseModel, TypeAdapter

from hueify.clip.models import (
    BRIDGE_READ_CONTEXT,
    HueApiResponse,
    HueRequest,
    ResourceIdentifier,
)
from hueify.credentials import HueBridgeCredentials

_HUE_API_BASE_PATH = "/clip/v2/resource"
_WRITE_RESPONSE = TypeAdapter(HueApiResponse[ResourceIdentifier])


def _write_payload(data: BaseModel) -> dict[str, Any]:
    if isinstance(data, HueRequest):
        # Validate field values again, including any pre-built nested models.
        values = data.model_dump(mode="python", round_trip=True, warnings=False)
        data = type(data).model_validate(values)
    return data.model_dump(mode="json", exclude_none=True)


class HttpClient:
    def __init__(
        self,
        credentials: HueBridgeCredentials,
        timeout: float | httpx2.Timeout | None = 10.0,
        verify_ssl: bool | ssl.SSLContext = False,
        *,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self._bridge_url = f"https://{credentials.hue_bridge_ip}"
        self._base_url = f"{self._bridge_url}{_HUE_API_BASE_PATH}"
        self._headers = {
            "hue-application-key": credentials.hue_app_key,
            "Content-Type": "application/json",
        }
        self._client = httpx2.AsyncClient(
            timeout=timeout, verify=verify_ssl, http2=True, transport=transport
        )

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()

    async def get[T: BaseModel](
        self,
        endpoint: str,
        response_adapter: TypeAdapter[HueApiResponse[T]],
    ) -> HueApiResponse[T]:
        response = await self._client.get(self._url(endpoint), headers=self._headers)
        response.raise_for_status()
        return response_adapter.validate_json(
            response.content, extra="allow", context=BRIDGE_READ_CONTEXT
        )

    async def post(
        self, endpoint: str, data: BaseModel
    ) -> HueApiResponse[ResourceIdentifier]:
        response = await self._client.post(
            self._url(endpoint),
            headers=self._headers,
            json=_write_payload(data),
        )
        response.raise_for_status()
        return _WRITE_RESPONSE.validate_json(response.content)

    async def put(
        self, endpoint: str, data: BaseModel
    ) -> HueApiResponse[ResourceIdentifier]:
        response = await self._client.put(
            self._url(endpoint),
            headers=self._headers,
            json=_write_payload(data),
        )
        response.raise_for_status()
        return _WRITE_RESPONSE.validate_json(response.content)

    async def delete(self, endpoint: str) -> HueApiResponse[ResourceIdentifier]:
        response = await self._client.delete(self._url(endpoint), headers=self._headers)
        response.raise_for_status()
        return _WRITE_RESPONSE.validate_json(response.content)

    async def application_id(self) -> str | None:
        """The ``auth_v1`` ID under which the bridge knows this application key."""
        response = await self._client.get(
            f"{self._bridge_url}/auth/v1", headers=self._headers
        )
        response.raise_for_status()
        return response.headers.get("hue-application-id")

    async def close(self) -> None:
        await self._client.aclose()

    async def request_json(
        self, method: str, endpoint: str, data: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        """Send a literal JSON request below the CLIP resource root."""
        if endpoint and not re.fullmatch(
            r"[a-z][a-z0-9_]*(?:/[a-zA-Z0-9_-]+)*", endpoint
        ):
            raise ValueError("Expected a relative CLIP resource path")
        if method != "GET" and not endpoint:
            raise ValueError("A write needs a resource path")
        response = await self._client.request(
            method,
            self._url(endpoint),
            headers=self._headers,
            json=dict(data) if data is not None else None,
        )
        response.raise_for_status()
        return response.json()

    def _url(self, endpoint: str) -> str:
        if not endpoint:
            return self._base_url
        return f"{self._base_url}/{endpoint.lstrip('/')}"


class RawClient:
    """Unmodeled CLIP JSON, including null values and error envelopes."""

    def __init__(self, http: HttpClient) -> None:
        self._http = http

    async def get(self, path: str = "") -> dict[str, Any]:
        return await self._http.request_json("GET", path)

    async def put(self, path: str, data: Mapping[str, Any]) -> dict[str, Any]:
        return await self._http.request_json("PUT", path, data)

    async def post(self, path: str, data: Mapping[str, Any]) -> dict[str, Any]:
        return await self._http.request_json("POST", path, data)

    async def delete(self, path: str) -> dict[str, Any]:
        return await self._http.request_json("DELETE", path)
