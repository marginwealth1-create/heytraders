"""26 Nov: an admin Positions row for SILVER26NOV153000CE flickered between
600 (live) and 260 — a 25 Nov price. A worker that found no live snapshot
fell back to `mdlast`, which only a warm get_quote ever refreshed; and a
worker that once led the feed kept serving its frozen in-memory prices.

- Only the feed leader prices from its own state; any other worker reads the
  leader's mdlive snapshot first.
- Losing the feed drops the frozen prices and closes its Kite socket; a
  worker that isn't the feed leader caches no tick.
- With no snapshot, a non-leader has no live price for a symbol token (no
  REST fallback), only the last one for display.
- The leader keeps `mdlast` as fresh as mdlive (every few seconds).
"""

from __future__ import annotations

from unittest.mock import patch

from app.services import market_data_service as mds
from app.services.zerodha_service import zerodha


def _not_leader():
    return patch.object(mds, "_is_feed_leader", False)


def test_losing_the_feed_drops_its_frozen_prices():
    mds._state["TQS0"] = {"token": "TQS0", "ltp": 260.0}
    zerodha.ticks_by_token[777] = {"token": 777, "symbol": "TQSX", "ltp": 260.0}
    zerodha.ticks_by_symbol["TQSX"] = zerodha.ticks_by_token[777]
    try:
        mds.set_feed_leader(True)
        mds.set_feed_leader(False)
        assert "TQS0" not in mds._state
        assert 777 not in zerodha.ticks_by_token and "TQSX" not in zerodha.ticks_by_symbol
    finally:
        mds.set_feed_leader(False)


def test_losing_the_feed_closes_its_kite_socket_and_ignores_late_ticks():
    # 30 Nov, SX29V3: the ex-leader's socket stayed up 14 h after the handover,
    # died at 07:06 IST, and its last tick (Friday's 211.75) priced a NIFTY PE
    # entry at 09:51 while the book stood at 58.
    stopped: list = []
    tick = {"instrument_token": 778, "last_price": 211.75, "exchange_timestamp": 1}
    try:
        with patch.object(zerodha, "_stop_ticker", lambda: stopped.append(1)):
            mds.set_feed_leader(True)
            mds.set_feed_leader(False)
        assert stopped == [1]
        zerodha._handle_parsed_ticks([tick])  # a frame still in flight
        assert 778 not in zerodha.ticks_by_token
    finally:
        zerodha.ticks_by_token.pop(778, None)
        mds.set_feed_leader(False)


async def test_a_non_leader_serves_the_leaders_snapshot_not_its_own_state():
    mds._state["TQS1"] = {"token": "TQS1", "ltp": 260.0, "bid": 259.0, "ask": 261.0}
    mds._quote_cache.pop("TQS1", None)

    async def snapshot(_token):
        return {"token": "TQS1", "ltp": 600.0, "bid": 598.0, "ask": 602.0}

    try:
        with _not_leader(), patch.object(mds, "_read_mdlive", snapshot):
            q = await mds.get_quote("TQS1")
        assert (q["ltp"], q["bid"], q["ask"]) == (600.0, 598.0, 602.0)
    finally:
        mds._state.pop("TQS1", None)
        mds._quote_cache.pop("TQS1", None)


async def test_a_non_leader_without_a_snapshot_shows_only_the_last_price():
    mds._state["TQSBTC"] = {"token": "TQSBTC", "ltp": 999.0}
    mds._quote_cache.pop("TQSBTC", None)

    async def none(_token):
        return None

    async def last(_key):
        return {"ltp": 61000.0, "ts": 1}

    try:
        with (
            _not_leader(),
            patch.object(mds, "_read_mdlive", none),
            patch.object(mds, "subscribe", lambda _t: None),
            patch.object(mds, "cache_get", last),
        ):
            q = await mds.get_quote("TQSBTC")
        assert float(q["ltp"]) == 0 and q["last_ltp"] == 61000.0 and q["stale"]
    finally:
        mds._state.pop("TQSBTC", None)
        mds._quote_cache.pop("TQSBTC", None)


async def test_the_leader_keeps_mdlast_fresh_every_few_seconds():
    written: list[str] = []

    class Pipe:
        def set(self, key, *_a, **_k):
            written.append(key.split(":")[0])

        async def execute(self):
            return None

    class Redis:
        def pipeline(self, transaction=False):
            return Pipe()

    mds._mdlast_written.pop("TQS2", None)
    quote = {"token": "TQS2", "ltp": 600.0, "open": 450.0, "high": 1084.5, "low": 439.0, "prev_close": 377.5}
    with patch("app.core.redis_client.get_redis", Redis):
        await mds._write_mdlive_batch([("TQS2", quote)])
        await mds._write_mdlive_batch([("TQS2", quote)])  # the next tick: mdlive only
    assert written == ["mdlive", "mdlast", "mdlive"]
    mds._mdlast_written.pop("TQS2", None)
