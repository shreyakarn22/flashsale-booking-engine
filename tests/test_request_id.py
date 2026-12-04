import re

import httpx
import pytest

UUID4_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"
)


async def test_valid_request_id_is_echoed(client: httpx.AsyncClient):
    resp = await client.get("/no-such-path", headers={"X-Request-ID": "abc-123-DEF"})

    assert resp.headers["X-Request-ID"] == "abc-123-DEF"
    # The same id appears in the JSON error body.
    assert resp.json()["error"]["request_id"] == "abc-123-DEF"


async def test_request_id_is_generated_when_absent(client: httpx.AsyncClient):
    resp = await client.get("/no-such-path")

    assert UUID4_RE.match(resp.headers["X-Request-ID"])


@pytest.mark.parametrize(
    "bad_id",
    [
        "a" * 65,  # too long
        "has space",
        "semi;colon",
        "under_score",
        "<script>",
    ],
)
async def test_invalid_request_id_is_replaced(client: httpx.AsyncClient, bad_id: str):
    resp = await client.get("/no-such-path", headers={"X-Request-ID": bad_id})

    returned = resp.headers["X-Request-ID"]
    assert returned != bad_id
    assert UUID4_RE.match(returned)


async def test_64_char_request_id_is_accepted(client: httpx.AsyncClient):
    ok_id = "a" * 64

    resp = await client.get("/no-such-path", headers={"X-Request-ID": ok_id})

    assert resp.headers["X-Request-ID"] == ok_id


async def test_non_ascii_request_id_is_replaced(client: httpx.AsyncClient):
    # httpx only sends non-ASCII header values as raw bytes.
    resp = await client.get("/no-such-path", headers={"X-Request-ID": "café".encode()})

    assert UUID4_RE.match(resp.headers["X-Request-ID"])
