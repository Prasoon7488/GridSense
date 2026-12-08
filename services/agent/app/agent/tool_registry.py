
from app.tools.operational_tools import (
    get_meter_details,
    get_feeder_status,
    get_nearby_complaints,
    get_crew_availability,
)

from app.services.service_clients import (
    get_forecast,
    get_anomaly_flags,
    ask_knowledge,
)

from app.repositories.csv_repository import repository


# --------------------------------------------------
# HELPER TOOL: FIND FEEDER BY AREA
# --------------------------------------------------

def find_feeder_by_area(area: str):

    matches = repository.find_feeder_by_area(area)

    return {
        "area": area,
        "matches": matches,
        "match_count": len(matches),
    }


# --------------------------------------------------
# TOOL FUNCTION REGISTRY
# --------------------------------------------------

TOOL_FUNCTIONS = {
    "get_meter_details": get_meter_details,
    "get_feeder_status": get_feeder_status,
    "get_nearby_complaints": get_nearby_complaints,
    "get_crew_availability": get_crew_availability,
    "find_feeder_by_area": find_feeder_by_area,

    # External service tools
    "get_forecast": get_forecast,
    "get_anomaly_flags": get_anomaly_flags,
    "ask_knowledge": ask_knowledge,
}


# --------------------------------------------------
# GROQ FUNCTION-CALLING SCHEMAS
# --------------------------------------------------

GROQ_TOOLS = [

    # 1. FIND FEEDER BY AREA
    {
        "type": "function",
        "function": {
            "name": "find_feeder_by_area",
            "description": (
                "Find the feeder associated with a locality "
                "listed in the feeder master data."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "area": {
                        "type": "string"
                    }
                },
                "required": ["area"],
                "additionalProperties": False
            }
        }
    },

    # 2. GET METER DETAILS
    {
        "type": "function",
        "function": {
            "name": "get_meter_details",
            "description": (
                "Look up a meter reference and identify its feeder."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "meter_id": {
                        "type": "string"
                    }
                },
                "required": ["meter_id"],
                "additionalProperties": False
            }
        }
    },

    # 3. GET FEEDER STATUS
    {
        "type": "function",
        "function": {
            "name": "get_feeder_status",
            "description": (
                "Get feeder master information and the latest "
                "recorded historical outage at or before the "
                "complaint reference timestamp. This does not "
                "provide live feeder status."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "feeder_id": {
                        "type": "string"
                    },
                    "reference_ts": {
                        "type": ["string", "null"],
                        "description": (
                            "Complaint reference timestamp in "
                            "ISO 8601 format, including timezone "
                            "when known."
                        )
                    }
                },
                "required": ["feeder_id"],
                "additionalProperties": False
            }
        }
    },

    # 4. GET NEARBY COMPLAINTS
    {
        "type": "function",
        "function": {
            "name": "get_nearby_complaints",
            "description": (
                "Find complaints associated with a feeder or "
                "area during a specified time window."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "feeder_id": {
                        "type": ["string", "null"]
                    },
                    "area": {
                        "type": ["string", "null"]
                    },
                    "reference_ts": {
                        "type": "string"
                    },
                    "window_hours": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 72
                    }
                },
                "required": [
                    "feeder_id",
                    "area",
                    "reference_ts",
                    "window_hours"
                ],
                "additionalProperties": False
            }
        }
    },

    # 5. GET CREW AVAILABILITY
    {
        "type": "function",
        "function": {
            "name": "get_crew_availability",
            "description": (
                "Find crews recorded as available in a zone, "
                "optionally filtered by skill. This is a CSV "
                "snapshot, not proof of live availability."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "zone": {
                        "type": "string"
                    },
                    "required_skill": {
                        "type": ["string", "null"],
                        "enum": [
                            "line",
                            "transformer",
                            "meter",
                            None
                        ]
                    }
                },
                "required": [
                    "zone",
                    "required_skill"
                ],
                "additionalProperties": False
            }
        }
    },

    # 6. GET FORECAST
    {
        "type": "function",
        "function": {
            "name": "get_forecast",
            "description": (
                "Get hourly demand forecasts for a feeder. "
                "Use this when investigating feeder demand "
                "or planning operational response."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "feeder_id": {
                        "type": "string"
                    },
                    "horizon": {
                        "type": "integer",
                        "enum": [24],
                        "default": 24
                    },
                    "forecast_date": {
                        "type": ["string", "null"],
                        "description": "Optional YYYY-MM-DD; otherwise the API's latest supported date is used."
                    }
                },
                "required": ["feeder_id"],
                "additionalProperties": False
            }
        }
    },

    # 7. GET ANOMALY FLAGS
    {
        "type": "function",
        "function": {
            "name": "get_anomaly_flags",
            "description": (
                "Get anomaly-risk predictions for one meter or a sample of meters on a feeder. "
                "Feeder predictions are sampled, and anomaly risk is not proof of wrongdoing."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "feeder_id": {
                        "type": ["string", "null"]
                    },
                    "meter_id": {
                        "type": ["string", "null"]
                    },
                    "top_k": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 100,
                        "default": 10
                    },
                    "prediction_date": {
                        "type": ["string", "null"],
                        "description": "Optional YYYY-MM-DD; otherwise uses the latest supported reading."
                    },
                    "hour": {
                        "type": ["integer", "null"],
                        "minimum": 0,
                        "maximum": 23
                    }
                },
                "required": [],
                "additionalProperties": False
            }
        }
    },

    # 8. ASK KNOWLEDGE / RAG
    {
        "type": "function",
        "function": {
            "name": "ask_knowledge",
            "description": (
                "Ask the GridSense Knowledge service for "
                "answers from approved procedures and standards. "
                "Use it to verify operational and safety procedures. "
                "Respect refusals and citations."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {
                        "type": "string",
                        "minLength": 5
                    },
                    "filters": {
                        "type": "object"
                    }
                },
                "required": ["question"],
                "additionalProperties": False
            }
        }
    },

]
