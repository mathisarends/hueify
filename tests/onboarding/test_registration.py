import asyncio
from unittest.mock import AsyncMock, patch

import httpx2
import pytest

from hueify import BridgeError, HueifyError
from hueify.onboarding import register_app_key


def response_with(payload: list) -> httpx2.Response:
    return httpx2.Response(
        200, json=payload, request=httpx2.Request("POST", "https://192.168.1.50/api")
    )


@pytest.mark.asyncio
async def test_register_app_key_succeeds_once_the_link_button_was_pressed() -> None:
    success = response_with(
        [{"success": {"username": "abc123", "clientkey": "A" * 32}}]
    )
    with (
        patch.object(asyncio, "sleep") as sleep,
        patch.object(
            httpx2.AsyncClient, "post", new_callable=AsyncMock, return_value=success
        ) as post,
    ):
        app = await register_app_key("192.168.1.50")

    assert app.app_key == "abc123"
    assert app.client_key == "A" * 32
    sleep.assert_not_awaited()
    assert post.await_args.args[0] == "https://192.168.1.50/api"
    assert post.await_args.kwargs["json"] == {
        "devicetype": "hueify#setup",
        "generateclientkey": True,
    }


@pytest.mark.asyncio
async def test_register_app_key_polls_until_the_link_button_is_pressed() -> None:
    not_pressed = response_with(
        [{"error": {"type": 101, "description": "link button not pressed"}}]
    )
    success = response_with([{"success": {"username": "def456"}}])
    with (
        patch.object(asyncio, "sleep"),
        patch.object(
            httpx2.AsyncClient,
            "post",
            new_callable=AsyncMock,
            side_effect=[not_pressed, not_pressed, success],
        ) as post,
    ):
        app = await register_app_key("192.168.1.50")

    assert app.app_key == "def456"
    assert post.await_count == 3


@pytest.mark.asyncio
async def test_register_app_key_tolerates_a_bridge_without_a_client_key() -> None:
    success = response_with([{"success": {"username": "abc123"}}])
    with patch.object(
        httpx2.AsyncClient, "post", new_callable=AsyncMock, return_value=success
    ):
        app = await register_app_key("192.168.1.50")

    assert app.client_key is None


@pytest.mark.asyncio
async def test_register_app_key_times_out_after_the_link_button_is_never_pressed() -> (
    None
):
    not_pressed = response_with(
        [{"error": {"type": 101, "description": "link button not pressed"}}]
    )
    with (
        patch.object(asyncio, "sleep"),
        patch.object(
            httpx2.AsyncClient, "post", new_callable=AsyncMock, return_value=not_pressed
        ),
        pytest.raises(TimeoutError, match="Link button was not pressed"),
    ):
        await register_app_key("192.168.1.50")


@pytest.mark.asyncio
async def test_register_app_key_uses_a_custom_device_type() -> None:
    success = response_with([{"success": {"username": "abc123"}}])
    with patch.object(
        httpx2.AsyncClient, "post", new_callable=AsyncMock, return_value=success
    ) as post:
        await register_app_key("192.168.1.50", device_type="my-app#laptop")

    assert post.await_args.kwargs["json"]["devicetype"] == "my-app#laptop"


@pytest.mark.asyncio
@pytest.mark.parametrize("with_link_error", [False, True])
async def test_non_link_errors_fail_immediately_with_the_original_details(
    with_link_error,
):
    payload = [
        {
            "error": {
                "type": 7,
                "address": "/devicetype",
                "description": "invalid value for devicetype",
            }
        }
    ]
    if with_link_error:
        payload.insert(
            0, {"error": {"type": 101, "description": "link button not pressed"}}
        )
    with (
        patch.object(asyncio, "sleep") as sleep,
        patch.object(
            httpx2.AsyncClient,
            "post",
            new_callable=AsyncMock,
            return_value=response_with(payload),
        ) as post,
        pytest.raises(BridgeError, match="invalid value for devicetype") as caught,
    ):
        await register_app_key("192.168.1.50")

    assert caught.value.errors[-1].model_dump() == payload[-1]["error"]
    post.assert_awaited_once()
    sleep.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [403, 500, 503])
async def test_http_registration_errors_are_not_retried(status):
    response = httpx2.Response(
        status,
        json=[{"success": {"username": "ignore"}}],
        request=httpx2.Request("POST", "https://bridge/api"),
    )
    with (
        patch.object(asyncio, "sleep") as sleep,
        patch.object(
            httpx2.AsyncClient, "post", new_callable=AsyncMock, return_value=response
        ) as post,
        pytest.raises(httpx2.HTTPStatusError) as caught,
    ):
        await register_app_key("192.168.1.50")

    assert caught.value.response.status_code == status
    post.assert_awaited_once()
    sleep.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [pytest.param([], id="no-result"), pytest.param([{}], id="empty-result")],
)
async def test_empty_registration_results_do_not_become_link_button_timeouts(payload):
    with (
        patch.object(asyncio, "sleep") as sleep,
        patch.object(
            httpx2.AsyncClient,
            "post",
            new_callable=AsyncMock,
            return_value=response_with(payload),
        ),
        pytest.raises(HueifyError, match="no registration result"),
    ):
        await register_app_key("192.168.1.50")

    sleep.assert_not_awaited()
