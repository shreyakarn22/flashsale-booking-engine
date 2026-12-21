"""/docs is generated from /openapi.json: check what it promises."""

import httpx
import pytest

OPERATIONS = [
    ("/shows", "get"),
    ("/shows/{show_id}", "get"),
    ("/shows/{show_id}/seats", "get"),
    ("/shows/{show_id}/queue/stats", "get"),
    ("/bookings/{booking_id}", "get"),
    ("/bookings", "post"),
]


@pytest.fixture
async def spec(client: httpx.AsyncClient) -> dict:
    return (await client.get("/openapi.json")).json()


@pytest.mark.parametrize(("path", "method"), OPERATIONS)
async def test_every_endpoint_has_a_summary_and_a_success_response_model(
    spec: dict, path: str, method: str
):
    op = spec["paths"][path][method]

    ok = "201" if method == "post" else "200"
    assert op["summary"]
    assert "$ref" in str(op["responses"][ok]["content"]["application/json"]["schema"])


@pytest.mark.parametrize(
    ("path", "method", "codes"),
    [
        ("/shows/{show_id}", "get", {"404", "422"}),
        ("/shows/{show_id}/seats", "get", {"404", "422"}),
        ("/shows/{show_id}/queue/stats", "get", {"404", "503"}),
        ("/bookings/{booking_id}", "get", {"404", "422"}),
        ("/bookings", "post", {"404", "409", "422"}),
    ],
)
async def test_error_responses_are_documented_with_the_error_model(
    spec: dict, path: str, method: str, codes: set[str]
):
    responses = spec["paths"][path][method]["responses"]

    for code in codes:
        schema = responses[code]["content"]["application/json"]["schema"]
        assert schema["$ref"].endswith("/ErrorResponse"), code
        assert responses[code]["description"]


async def test_post_bookings_documents_the_idempotency_key_header(spec: dict):
    params = spec["paths"]["/bookings"]["post"]["parameters"]

    header = next(p for p in params if p["name"].lower() == "idempotency-key")
    assert header["in"] == "header"
    assert header["required"] is True


async def test_seat_status_enum_lists_available_held_booked(spec: dict):
    enum = spec["components"]["schemas"]["SeatStatus"]["enum"]

    assert enum == ["available", "held", "booked"]
