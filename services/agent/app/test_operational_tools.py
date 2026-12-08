
from app.tools.operational_tools import (
    get_meter_details,
    get_feeder_status,
    get_nearby_complaints,
    get_crew_availability,
)

print("\n========== TEST 1: METER LOOKUP ==========")

result = get_meter_details("M000001")
print(result.model_dump_json(indent=2))


print("\n========== TEST 2: FEEDER LOOKUP ==========")

result = get_feeder_status("F01")
print(result.model_dump_json(indent=2))


print("\n========== TEST 3: NEARBY COMPLAINTS ==========")

result = get_nearby_complaints(
    feeder_id="F01",
    area=None,
    reference_ts="2023-01-10T12:00:00+05:30",
    window_hours=72,
)
print(result.model_dump_json(indent=2))


print("\n========== TEST 4: CREW AVAILABILITY ==========")

result = get_crew_availability(
    zone="Z1",
    required_skill="line",
)
print(result.model_dump_json(indent=2))
