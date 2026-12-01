"""Diagnostic script: inspect every override layer for COMMODITIES / XAUUSD."""

from __future__ import annotations

import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.database import close_database, init_database
from app.models.netting import (
    BrokerSegmentOverride,
    NettingScriptOverride,
    NettingSegment,
    SubAdminSegmentOverride,
    SuperAdminSegmentOverride,
    UserSegmentOverride,
)


def _fmt(doc) -> str:
    return (
        f"mode={getattr(doc, 'marginCalcMode', None)} "
        f"intra={getattr(doc, 'intradayMargin', None)} "
        f"ovn={getattr(doc, 'overnightMargin', None)} "
        f"comm={getattr(doc, 'commissionType', None)}:{getattr(doc, 'commission', None)}"
    )


async def main():
    await init_database()
    print("=== 1. NettingSegment (COMMODITIES) ===")
    seg = await NettingSegment.find_one(NettingSegment.name == "COMMODITIES")
    print(" ", _fmt(seg) if seg else "NOT FOUND")

    print("\n=== 2. SuperAdminSegmentOverride (COMMODITIES) ===")
    for d in await SuperAdminSegmentOverride.find(SuperAdminSegmentOverride.segment_name == "COMMODITIES").to_list():
        print(f"  sa={d.super_admin_id} -> {_fmt(d)}")

    print("\n=== 3. SubAdminSegmentOverride (COMMODITIES) ===")
    for d in await SubAdminSegmentOverride.find(SubAdminSegmentOverride.segment_name == "COMMODITIES").to_list():
        print(f"  sub_admin={d.sub_admin_id} -> {_fmt(d)}")

    print("\n=== 4. BrokerSegmentOverride (COMMODITIES) ===")
    for d in await BrokerSegmentOverride.find(BrokerSegmentOverride.segment_name == "COMMODITIES").to_list():
        print(f"  broker={d.broker_id} -> {_fmt(d)}")

    print("\n=== 5. NettingScriptOverride (COMMODITIES / XAUUSD) ===")
    for d in await NettingScriptOverride.find(NettingScriptOverride.segment_name == "COMMODITIES").to_list():
        print(f"  sym={d.symbol} admin={d.scope_admin_id} broker={d.scope_broker_id} -> {_fmt(d)}")

    print("\n=== 6. UserSegmentOverride (COMMODITIES) ===")
    for d in await UserSegmentOverride.find(UserSegmentOverride.segment_name == "COMMODITIES").to_list():
        print(f"  user={d.user_id} sym={d.symbol} -> {_fmt(d)}")

    await close_database()


if __name__ == "__main__":
    asyncio.run(main())
