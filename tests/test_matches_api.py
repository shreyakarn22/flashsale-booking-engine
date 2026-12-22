"""C0: matches list, show detail with blocks, richer seat map, queue stats,
and the per-show waiting room switch. Real Postgres and Redis."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta, timezone

import httpx
import pytest
from redis.asyncio import Redis
from sqlalchemy import text

from app.seed import MATCHES, seed_matches
from app.services import waiting_room
from tests.conftest import CommittedShow, build_api
from tests.hold_utils import post_hold
from tests.test_waiting_room import join

IST = timezone(timedelta(hours=5, minutes=30))
HOT = "Mumbai vs Chennai"
VENUE_NAMES = (
    "Wankhede Stadium",
    "M. Chinnaswamy Stadium",
    "M. A. Chidambaram Stadium",
)


def by_name(shows: list[dict]) -> dict[str, dict]:
    return {s["name"]: s for s in shows}


@pytest.fixture
async def seeded(committed_show: CommittedShow) -> AsyncIterator[dict[str, int]]:
    """The 6 demo matches, really committed. Returns {match name: show id}."""
    engine = committed_show.engine
    async with engine.begin() as c:
        ids = await seed_matches(c, now=datetime.now(UTC))
        names = {
            show_id: name
            for show_id, name in (
                await c.execute(
                    text("SELECT id, name FROM shows WHERE id = ANY(:ids)"),
                    {"ids": ids},
                )
            )
        }
    try:
        yield {names[i]: i for i in ids}
    finally:
        async with engine.begin() as c:
            params = {"ids": ids, "v": list(VENUE_NAMES)}
            await c.execute(text("DELETE FROM idempotency_keys"))
            await c.execute(
                text("DELETE FROM bookings WHERE show_id = ANY(:ids)"), params
            )
            await c.execute(text("DELETE FROM seats WHERE show_id = ANY(:ids)"), params)
            await c.execute(text("DELETE FROM shows WHERE id = ANY(:ids)"), params)
            await c.execute(text("DELETE FROM venues WHERE name = ANY(:v)"), params)


# --- GET /shows: new fields --------------------------------------------------


async def test_list_has_the_new_fields_for_a_plain_show(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    shows = (await api.get("/shows")).json()
    main = next(s for s in shows if s["id"] == committed_show.show_id)

    assert main["city"] is None
    assert (main["home_team"], main["away_team"], main["sale_opens_at"]) == (
        None,
        None,
        None,
    )
    assert main["status"] == "on_sale"
    assert main["seats_left"] == 20
    assert main["waiting_count"] is None
    # 250000 paise + 10% fee (25000), for the only price in the show.
    assert (main["min_all_in_paise"], main["max_all_in_paise"]) == (275_000, 275_000)
    # The old fields are still there.
    assert main["seats_total"] == 20 and main["seats_available"] == 20


async def test_the_fee_setting_changes_the_all_in_price(
    committed_show: CommittedShow, redis_client: Redis
):
    async with build_api(committed_show, redis=redis_client, booking_fee_bps=0) as c:
        shows = (await c.get("/shows")).json()
    main = next(s for s in shows if s["id"] == committed_show.show_id)

    assert main["min_all_in_paise"] == 250_000


async def test_the_all_in_range_spans_the_cheapest_and_dearest_seat(
    api: httpx.AsyncClient, seeded: dict[str, int]
):
    shows = by_name((await api.get("/shows")).json())

    # Mumbai: cheapest block 1500 rupees, dearest 6950, plus 10%.
    assert shows[HOT]["min_all_in_paise"] == 165_000
    assert shows[HOT]["max_all_in_paise"] == 764_500
    # Chennai is 90%: 1350 and 6255 rupees, plus 10%.
    chennai = shows["Chennai vs Gujarat"]
    assert chennai["min_all_in_paise"] == 148_500
    assert chennai["max_all_in_paise"] == 688_050


async def test_the_six_demo_matches_have_the_prototype_statuses(
    api: httpx.AsyncClient, seeded: dict[str, int]
):
    shows = by_name((await api.get("/shows")).json())

    assert {n: shows[n]["status"] for n in seeded} == {
        "Mumbai vs Chennai": "queue",
        "Bengaluru vs Kolkata": "filling_fast",
        "Chennai vs Rajasthan": "opens_at",
        "Mumbai vs Delhi": "on_sale",
        "Bengaluru vs Hyderabad": "sold_out",
        "Chennai vs Gujarat": "on_sale",
    }
    assert [m.name for m in MATCHES] == list(seeded)  # same order as the seed
    assert shows["Bengaluru vs Kolkata"]["seats_left"] == 75
    assert shows["Bengaluru vs Hyderabad"]["seats_left"] == 0
    assert shows[HOT]["seats_left"] == 500
    assert shows["Chennai vs Rajasthan"]["sale_opens_at"] is not None
    assert (shows[HOT]["home_team"], shows[HOT]["away_team"]) == ("MI", "CSK")


async def test_waiting_count_is_shown_only_when_the_waiting_room_is_on(
    api: httpx.AsyncClient, seeded: dict[str, int], redis_client: Redis
):
    for user in ("a", "b", "c"):
        await api.post(f"/shows/{seeded[HOT]}/queue", json={"user_id": user})

    shows = by_name((await api.get("/shows")).json())

    assert shows[HOT]["waiting_count"] == 3
    others = [s for n, s in shows.items() if n in seeded and n != HOT]
    assert {s["waiting_count"] for s in others} == {None}


async def test_the_global_setting_turns_the_waiting_room_on_for_every_show(
    seeded: dict[str, int], committed_show: CommittedShow, redis_client: Redis
):
    async with build_api(
        committed_show, redis=redis_client, waiting_room_required=True
    ) as c:
        shows = by_name((await c.get("/shows")).json())

    assert shows["Mumbai vs Delhi"]["status"] == "queue"
    assert shows["Mumbai vs Delhi"]["waiting_count"] == 0
    assert shows["Bengaluru vs Hyderabad"]["status"] == "sold_out"  # still sold out


async def test_waiting_count_is_null_when_redis_is_down(
    committed_show: CommittedShow, seeded: dict[str, int]
):
    dead = Redis.from_url("redis://127.0.0.1:1/0")
    try:
        async with build_api(committed_show, redis=dead) as c:
            resp = await c.get("/shows")
    finally:
        await dead.aclose()

    assert resp.status_code == 200
    assert by_name(resp.json())[HOT]["waiting_count"] is None


# --- GET /shows: filters -----------------------------------------------------


async def test_city_filter_ignores_case(api: httpx.AsyncClient, seeded: dict[str, int]):
    shows = (await api.get("/shows", params={"city": "chennai"})).json()

    assert sorted(s["name"] for s in shows) == [
        "Chennai vs Gujarat",
        "Chennai vs Rajasthan",
    ]
    assert {s["city"] for s in shows} == {"Chennai"}


async def test_an_unknown_city_gives_an_empty_list(
    api: httpx.AsyncClient, seeded: dict[str, int]
):
    resp = await api.get("/shows", params={"city": "Pune"})

    assert resp.status_code == 200
    assert resp.json() == []


async def test_date_filter_finds_the_match_on_that_day_in_india(
    api: httpx.AsyncClient, seeded: dict[str, int]
):
    tomorrow = (datetime.now(UTC).astimezone(IST) + timedelta(days=1)).date()

    shows = (await api.get("/shows", params={"date": tomorrow.isoformat()})).json()

    assert [s["name"] for s in shows] == [HOT]


async def test_date_filter_uses_the_indian_day_not_the_utc_day(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    # 20:00 UTC on 1 Jan is 01:30 IST on 2 Jan.
    async with committed_show.engine.begin() as c:
        await c.execute(
            text("UPDATE shows SET starts_at = :t WHERE id = :id"),
            {
                "t": datetime(2030, 1, 1, 20, 0, tzinfo=UTC),
                "id": committed_show.show_id,
            },
        )

    on_utc_day = (await api.get("/shows", params={"date": "2030-01-01"})).json()
    on_ist_day = (await api.get("/shows", params={"date": "2030-01-02"})).json()

    assert [s["id"] for s in on_ist_day] == [committed_show.show_id]
    assert on_utc_day == []


async def test_city_and_date_filters_combine(
    api: httpx.AsyncClient, seeded: dict[str, int]
):
    tomorrow = (datetime.now(UTC).astimezone(IST) + timedelta(days=1)).date()

    hit = await api.get("/shows", params={"city": "Mumbai", "date": str(tomorrow)})
    miss = await api.get("/shows", params={"city": "Chennai", "date": str(tomorrow)})

    assert [s["name"] for s in hit.json()] == [HOT]
    assert miss.json() == []


async def test_a_bad_date_is_422(api: httpx.AsyncClient):
    assert (await api.get("/shows", params={"date": "tomorrow"})).status_code == 422


# --- GET /shows/{id} ---------------------------------------------------------


async def test_detail_of_a_plain_show_has_no_blocks(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    resp = await api.get(f"/shows/{committed_show.show_id}")

    assert resp.status_code == 200
    body = resp.json()
    assert body["blocks"] == []
    assert body["booking_fee_bps"] == 1000
    assert body["id"] == committed_show.show_id and body["status"] == "on_sale"


async def test_detail_of_an_unknown_show_is_404(api: httpx.AsyncClient):
    resp = await api.get("/shows/999999999")

    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "show_not_found"


async def test_detail_with_a_non_numeric_id_is_422(api: httpx.AsyncClient):
    assert (await api.get("/shows/abc")).status_code == 422


async def test_detail_lists_the_12_blocks_in_layout_order(
    api: httpx.AsyncClient, seeded: dict[str, int]
):
    body = (await api.get(f"/shows/{seeded[HOT]}")).json()

    codes = [b["block_code"] for b in body["blocks"]]
    assert codes == [
        "N.L", "N.U", "NE.L", "NE.U", "SE.L", "SE.U",
        "S.L", "S.U", "SW.L", "SW.U", "NW.L", "NW.U",
    ]  # fmt: skip
    assert sum(b["seats_left"] for b in body["blocks"]) == 500
    assert body["waiting_count"] == 0


async def test_detail_block_values_for_one_block(
    api: httpx.AsyncClient, seeded: dict[str, int]
):
    body = (await api.get(f"/shows/{seeded[HOT]}")).json()
    block = body["blocks"][0]

    assert block["block_code"] == "N.L"
    assert block["stand_name"] == "North Pavilion"
    assert block["level"] == "lower"
    assert "tier" not in block  # tier is the price band, not the level
    assert block["price_paise"] == 695_000
    assert block["fee_paise"] == 69_500
    assert block["seats_left"] == 41
    # Hand-computed: stand view 4.8 -> 96; row D (+2), its centre seat: 98.
    assert block["best_view_score"] == 98


async def test_block_average_matches_the_seat_map(
    api: httpx.AsyncClient, seeded: dict[str, int]
):
    show_id = seeded[HOT]
    blocks = (await api.get(f"/shows/{show_id}")).json()["blocks"]
    seats = (await api.get(f"/shows/{show_id}/seats")).json()["seats"]

    for block in blocks:
        scores = [
            s["view_score"] for s in seats if s["block_code"] == block["block_code"]
        ]
        mean_half_up = (2 * sum(scores) + len(scores)) // (2 * len(scores))
        assert block["avg_view_score"] == mean_half_up, block["block_code"]
        free = [
            s["view_score"]
            for s in seats
            if s["block_code"] == block["block_code"] and not s["restricted_view"]
        ]
        assert block["best_view_score"] == max(free)


async def test_booked_seats_reduce_seats_left_in_their_block(
    api: httpx.AsyncClient, seeded: dict[str, int], committed_show: CommittedShow
):
    show_id = seeded[HOT]
    seats = (await api.get(f"/shows/{show_id}/seats")).json()["seats"]
    taken = next(s["id"] for s in seats if s["block_code"] == "S.U")
    async with committed_show.engine.begin() as c:
        await c.execute(
            text(
                "INSERT INTO bookings (show_id, seat_id, user_id) VALUES (:s, :i, 'x')"
            ),
            {"s": show_id, "i": taken},
        )

    blocks = by_block((await api.get(f"/shows/{show_id}")).json()["blocks"])

    assert blocks["S.U"]["seats_left"] == 40
    assert blocks["S.L"]["seats_left"] == 41


def by_block(blocks: list[dict]) -> dict[str, dict]:
    return {b["block_code"]: b for b in blocks}


# --- GET /shows/{id}/seats ---------------------------------------------------


async def test_plain_seats_have_null_stadium_fields_and_a_fee(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    seat = (await api.get(f"/shows/{committed_show.show_id}/seats")).json()["seats"][0]

    assert seat["block_code"] is None and seat["level"] is None
    assert seat["row_label"] is None and seat["seat_number"] is None
    assert seat["view_score"] is None and seat["restricted_view"] is False
    assert seat["fee_paise"] == 25_000
    # The old fields are unchanged.
    assert (seat["tier"], seat["price_paise"], seat["status"]) == (
        "gold",
        250_000,
        "available",
    )


async def test_stadium_seat_fields(api: httpx.AsyncClient, seeded: dict[str, int]):
    body = (await api.get(f"/shows/{seeded[HOT]}/seats")).json()
    seats = body["seats"]

    assert body["holds_known"] is True
    assert len(seats) == 500
    first = seats[0]
    assert first["seat_no"] == "N.L-A1"
    assert (first["block_code"], first["level"]) == ("N.L", "lower")
    assert (first["row_label"], first["seat_number"]) == ("A", 1)
    assert (first["view_score"], first["restricted_view"]) == (88, False)
    assert (first["price_paise"], first["fee_paise"]) == (695_000, 69_500)
    assert first["tier"] == "platinum"  # the price band, not the level
    assert sum(s["restricted_view"] for s in seats) == 10
    assert all(0 <= s["view_score"] <= 100 for s in seats)


async def test_the_seat_map_shows_prebooked_seats_as_booked(
    api: httpx.AsyncClient, seeded: dict[str, int]
):
    seats = (await api.get(f"/shows/{seeded['Bengaluru vs Hyderabad']}/seats")).json()[
        "seats"
    ]

    assert {s["status"] for s in seats} == {"booked"}


# --- GET /shows/{id}/queue/stats ---------------------------------------------


async def test_queue_stats_count_the_people_waiting(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    w = committed_show
    empty = await api.get(f"/shows/{w.show_id}/queue/stats")
    for user in ("a", "b", "c"):
        await join(api, w, user)
    three = await api.get(f"/shows/{w.show_id}/queue/stats")

    assert empty.status_code == 200
    assert empty.json() == {"waiting_count": 0, "admit_per_second": 10}
    assert three.json() == {"waiting_count": 3, "admit_per_second": 10}


async def test_queue_stats_follow_the_admit_rate_setting(
    committed_show: CommittedShow, redis_client: Redis
):
    async with build_api(committed_show, redis=redis_client, admit_per_second=50) as c:
        resp = await c.get(f"/shows/{committed_show.show_id}/queue/stats")

    assert resp.json()["admit_per_second"] == 50


async def test_queue_stats_drop_when_people_are_admitted(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    for user in ("a", "b", "c"):
        await join(api, w, user)
    await waiting_room.admit_next(redis_client, w.show_id, 2, 60_000)

    resp = await api.get(f"/shows/{w.show_id}/queue/stats")

    assert resp.json()["waiting_count"] == 1


async def test_queue_stats_is_not_mistaken_for_a_user_called_stats(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    resp = await api.get(f"/shows/{committed_show.show_id}/queue/stats")

    assert resp.status_code == 200  # a user lookup would be 404 not_in_queue


async def test_queue_stats_for_an_unknown_show_is_404(api: httpx.AsyncClient):
    resp = await api.get("/shows/999999999/queue/stats")

    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "show_not_found"


async def test_queue_stats_with_redis_down_is_503(committed_show: CommittedShow):
    dead = Redis.from_url("redis://127.0.0.1:1/0")
    try:
        async with build_api(committed_show, redis=dead) as c:
            resp = await c.get(f"/shows/{committed_show.show_id}/queue/stats")
    finally:
        await dead.aclose()

    assert resp.status_code == 503


# --- the waiting room is required by the setting OR by the show --------------


async def test_a_show_with_its_own_waiting_room_switch_needs_admission(
    api: httpx.AsyncClient, committed_show: CommittedShow, redis_client: Redis
):
    w = committed_show
    async with w.engine.begin() as c:
        await c.execute(
            text("UPDATE shows SET waiting_room_enabled = true WHERE id = :id"),
            {"id": w.show_id},
        )
    seat = [w.seat_ids[0]]

    blocked = await post_hold(api, w, seat, "ann")
    await join(api, w, "ann")
    await waiting_room.admit_next(redis_client, w.show_id, 1, 60_000)
    allowed = await post_hold(api, w, seat, "ann")

    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "not_admitted"
    assert allowed.status_code == 201


async def test_the_show_switch_does_not_affect_other_shows(
    api: httpx.AsyncClient, committed_show: CommittedShow
):
    w = committed_show
    async with w.engine.begin() as c:
        await c.execute(
            text(
                "UPDATE shows SET waiting_room_enabled = true WHERE name = 'Other show'"
            )
        )

    # The main show has the switch off and the global setting is off.
    assert (await post_hold(api, w, [w.seat_ids[0]], "ann")).status_code == 201


# --- layout_key -------------------------------------------------------------


async def test_list_and_detail_name_the_venue_layout(
    api: httpx.AsyncClient, committed_show: CommittedShow, seeded: dict[str, int]
):
    shows = {s["id"]: s for s in (await api.get("/shows")).json()}

    assert shows[seeded[HOT]]["layout_key"] == "ipl-bowl"
    assert shows[committed_show.show_id]["layout_key"] is None
    detail = (await api.get(f"/shows/{seeded[HOT]}")).json()
    assert detail["layout_key"] == "ipl-bowl"
