import ssl
from typing import Any

import httpx2
from pydantic import BaseModel, TypeAdapter

from hueify.credentials import HueBridgeCredentials
from hueify.models import HueApiResponse, HueRequest, ResourceIdentifier
from hueify.models.base import _BRIDGE_READ_CONTEXT

_WRITE_RESPONSE = TypeAdapter(HueApiResponse[ResourceIdentifier])


def _write_payload(data: BaseModel) -> dict[str, Any]:
    if isinstance(data, HueRequest):
        # Validate field values again, including any pre-built nested models.
        values = data.model_dump(mode="python", round_trip=True, warnings=False)
        data = type(data).model_validate(values)
    return data.model_dump(mode="json", exclude_none=True)


class HttpClient:
    _HUE_API_BASE_PATH = "/clip/v2/resource"

    def __init__(
        self,
        credentials: HueBridgeCredentials,
        timeout: float | httpx2.Timeout | None = 10.0,
        verify_ssl: bool | ssl.SSLContext = False,
        *,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = f"https://{credentials.hue_bridge_ip}{self._HUE_API_BASE_PATH}"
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
            response.content, extra="allow", context=_BRIDGE_READ_CONTEXT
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

    async def close(self) -> None:
        await self._client.aclose()

    def _url(self, endpoint: str) -> str:
        if not endpoint:
            return self._base_url
        return f"{self._base_url}/{endpoint.lstrip('/')}"
