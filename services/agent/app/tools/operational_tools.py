
from datetime import datetime, timedelta, timezone
from typing import Optional

import pandas as pd

from app.repositories.csv_repository import repository
from app.schemas.tools import (
    FeederStatusInput,
    NearbyComplaintsInput,
    CrewAvailabilityInput,
    MeterDetailsInput,
    ToolResult,
)


def parse_timestamp(value: str) -> datetime:
    """
    Parse a timestamp and convert it to UTC.

    Naive timestamps are NOT silently assumed to be UTC.
    Complaint timestamps in the supplied dataset have offsets.
    Historical outage timestamps are handled separately as IST.
    """
    dt = datetime.fromisoformat(str(value))

    if dt.tzinfo is None:
        raise ValueError(
            "Timestamp must include a timezone offset"
        )

    return dt.astimezone(timezone.utc)


def get_meter_details(meter_id: str) -> ToolResult:

    args = MeterDetailsInput(meter_id=meter_id)

    meter = repository.get_meter(args.meter_id)

    if meter is None:
        return ToolResult(
            success=False,
            tool_name="get_meter_details",
            data={"meter_id": args.meter_id},
            limitation="Meter reference was not found."
        )

    return ToolResult(
        success=True,
        tool_name="get_meter_details",
        data={
            "meter_id": str(meter["meter_id"]),
            "feeder_id": str(meter["feeder_id"]),
            "category": str(meter["category"]),
            "locality": str(meter["locality"]),
            "sanctioned_kw": float(meter["sanctioned_kw"]),
        }
    )



from datetime import datetime, timezone
from typing import Optional

import pandas as pd

from app.repositories.csv_repository import CSVRepository


repository = CSVRepository()


def get_feeder_status(
    feeder_id: str,
    reference_ts: Optional[str] = None
) -> dict:
    """
    Return feeder master information and the latest recorded
    outage event at or before reference_ts.

    Outage timestamps in the CSV are naive IST timestamps.
    They are localized to Asia/Kolkata and converted to UTC.

    This CSV does not contain live telemetry. Therefore, this
    function never claims that a feeder is currently live or down.
    """

    feeder = repository.get_feeder(feeder_id)

    if feeder is None:
        return {
            "success": False,
            "tool_name": "get_feeder_status",
            "error": f"Feeder {feeder_id} was not found"
        }

    outages = repository.get_all("outage_events").copy()

    if outages.empty:
        return {
            "success": True,
            "tool_name": "get_feeder_status",
            "data": {
                "feeder": feeder,
                "current_status": "unknown",
                "latest_recorded_outage": None,
                "reference_ts": reference_ts,
                "limitation": (
                    "No live telemetry is available in the CSV data."
                )
            }
        }

    outages = outages[
        outages["feeder_id"].astype(str) == str(feeder_id)
    ].copy()

    if outages.empty:
        latest_event = None
    else:
        def convert_outage_time(value):
            timestamp = pd.Timestamp(value)

            if timestamp.tzinfo is None:
                timestamp = timestamp.tz_localize(
                    "Asia/Kolkata"
                )

            return timestamp.tz_convert("UTC")

        outages["start_utc"] = outages["start_ts"].apply(
            convert_outage_time
        )

        if reference_ts:
            reference_time = pd.Timestamp(reference_ts)

            if reference_time.tzinfo is None:
                reference_time = reference_time.tz_localize(
                    "Asia/Kolkata"
                )

            reference_time = reference_time.tz_convert("UTC")

            # Exclude outage records that began after the complaint time.
            outages = outages[
                outages["start_utc"] <= reference_time
            ]

        if outages.empty:
            latest_event = None
        else:
            latest_row = outages.sort_values(
                "start_utc",
                ascending=False
            ).iloc[0]

            latest_event = {
                "event_id": str(latest_row["event_id"]),
                "feeder_id": str(latest_row["feeder_id"]),
                "start_ts_utc": latest_row["start_utc"].isoformat(),
                "cause": str(latest_row["cause"]),
                "planned": str(latest_row["planned"])
            }

    return {
        "success": True,
        "tool_name": "get_feeder_status",
        "data": {
            "feeder": feeder,
            "current_status": "unknown",
            "latest_recorded_outage": latest_event,
            "reference_ts": reference_ts,
            "limitation": (
                "This is historical outage data, not live feeder "
                "telemetry. It cannot confirm the current feeder status."
            )
        }
    }


def get_nearby_complaints(
    feeder_id: Optional[str],
    area: Optional[str],
    reference_ts: str,
    window_hours: int = 6,
) -> ToolResult:

    args = NearbyComplaintsInput(
        feeder_id=feeder_id,
        area=area,
        reference_ts=reference_ts,
        window_hours=window_hours,
    )

    if not args.feeder_id and not args.area:
        raise ValueError(
            "Provide feeder_id or area to search complaints"
        )

    reference_time = parse_timestamp(args.reference_ts)

    start_time = reference_time - timedelta(
        hours=args.window_hours
    )

    complaints = repository.get_all("complaints")
    meters = repository.get_all("meters")
    feeders = repository.get_all("feeders")

    complaints = complaints.copy()

    complaints["received_utc"] = pd.to_datetime(
        complaints["received_ts"],
        errors="coerce",
        utc=True
    )

    time_mask = (
        (complaints["received_utc"] >= start_time)
        & (complaints["received_utc"] <= reference_time)
    )

    complaints = complaints[time_mask]

    matching_meter_ids = set()

    if args.feeder_id:

        matching_meter_ids = set(
            meters.loc[
                meters["feeder_id"].astype(str)
                == args.feeder_id,
                "meter_id"
            ].astype(str)
        )

    def matches_area(value):
        if not args.area:
            return False

        return (
            str(value).strip().casefold()
            == args.area.strip().casefold()
        )

    consumer_mask = complaints[
        "consumer_ref"
    ].astype(str).isin(matching_meter_ids)

    area_mask = complaints[
        "area_text"
    ].apply(matches_area)

    result = complaints[
        consumer_mask | area_mask
    ].copy()

    records = []

    for _, row in result.iterrows():
        records.append({
            "complaint_id": str(row["complaint_id"]),
            "received_ts": row["received_utc"].isoformat(),
            "area": str(row["area_text"]),
            "consumer_ref": str(row["consumer_ref"]),
            "complaint_text": str(row["text"]),
            "channel": str(row["channel"]),
        })

    return ToolResult(
        success=True,
        tool_name="get_nearby_complaints",
        data={
            "feeder_id": args.feeder_id,
            "area": args.area,
            "window_hours": args.window_hours,
            "complaint_count": len(records),
            "complaints": records,
        },
        limitation=(
            "Complaints are matched through known meter references "
            "or exact area_text matches. This does not prove that "
            "all complaints belong to the same physical outage."
        )
    )


def get_crew_availability(
    zone: str,
    required_skill: Optional[str] = None,
) -> ToolResult:

    args = CrewAvailabilityInput(
        zone=zone,
        required_skill=required_skill,
    )

    crews = repository.get_all("crews").copy()

    available = crews[
        (crews["zone"].astype(str) == args.zone)
        & (
            crews["status"].astype(str).str.lower()
            == "available"
        )
    ]

    if args.required_skill:
        available = available[
            available["skill"].astype(str).str.lower()
            == args.required_skill
        ]

    records = available.to_dict(orient="records")

    return ToolResult(
        success=True,
        tool_name="get_crew_availability",
        data={
            "zone": args.zone,
            "required_skill": args.required_skill,
            "available_crew_count": len(records),
            "crews": records,
        },
        limitation=(
            "Crew status comes from the supplied CSV snapshot. "
            "Confirm real-time availability before any assignment."
        )
    )
