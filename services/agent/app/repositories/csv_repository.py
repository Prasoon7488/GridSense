
from pathlib import Path
import pandas as pd

from app.core.config import AGENT_ROOT


# Project root:
# gridsense/services/agent/app/core/config.py
PROJECT_ROOT = AGENT_ROOT.parents[1]
DATA_DIR = PROJECT_ROOT / "data" / "raw"


class CSVRepository:

    def __init__(self, data_dir=DATA_DIR):

        self.data_dir = Path(data_dir)

        self.files = {
            "complaints": "complaints.csv",
            "labelled_examples": "complaints_labelled_examples.csv",
            "crews": "crews.csv",
            "outages": "outage_events.csv",
            "feeders": "feeders.csv",
            "meters": "meters.csv",
        }

        self.required_columns = {
            "complaints": [
                "complaint_id", "received_ts", "channel",
                "consumer_ref", "area_text", "text"
            ],
            "labelled_examples": [
                "complaint_id", "category", "feeder_id", "hazard"
            ],
            "crews": [
                "crew_id", "zone", "skill", "status", "base"
            ],
            "outages": [
                "event_id", "feeder_id", "start_ts",
                "end_ts", "cause", "planned"
            ],
            "feeders": [
                "feeder_id", "zone", "zone_name", "rated_kw",
                "areas", "n_meters", "area_type"
            ],
            "meters": [
                "meter_id", "feeder_id", "category",
                "sanctioned_kw", "install_date", "locality"
            ],
        }

        self.data = {}

        self.load_all()

    def load_all(self):

        for name, filename in self.files.items():

            file_path = self.data_dir / filename

            if not file_path.exists():
                raise FileNotFoundError(
                    f"Dataset not found: {file_path}"
                )

            df = pd.read_csv(
                file_path,
                dtype=str,
                keep_default_na=False
            )

            missing = (
                set(self.required_columns[name])
                - set(df.columns)
            )

            if missing:
                raise ValueError(
                    f"{filename} missing columns: {sorted(missing)}"
                )

            self.data[name] = df

            print(
                f"Loaded {filename}: {len(df)} records"
            )

    def get_all(self, dataset):

        if dataset not in self.data:
            raise ValueError(
                f"Unknown dataset: {dataset}"
            )

        return self.data[dataset].copy()

    def get_meter(self, meter_id):

        df = self.data["meters"]

        result = df[
            df["meter_id"].astype(str) == str(meter_id)
        ]

        if result.empty:
            return None

        return result.iloc[0].to_dict()

    def get_feeder(self, feeder_id):

        df = self.data["feeders"]

        result = df[
            df["feeder_id"].astype(str) == str(feeder_id)
        ]

        if result.empty:
            return None

        return result.iloc[0].to_dict()

    def find_feeder_by_area(self, area):

        feeders = self.data["feeders"]

        search_area = str(area).strip().casefold()

        matches = []

        for _, row in feeders.iterrows():

            areas = str(row["areas"]).split(";")

            known_areas = [
                item.strip().casefold()
                for item in areas
            ]

            if search_area in known_areas:
                matches.append(row.to_dict())

        return matches

    def get_crew_availability(self, zone):

        crews = self.data["crews"]

        result = crews[
            (crews["zone"].astype(str) == str(zone))
            & (
                crews["status"].astype(str).str.lower()
                == "available"
            )
        ]

        return result.to_dict(orient="records")

    def get_complaints_for_feeder(self, feeder_id):

        complaints = self.data["complaints"]
        meters = self.data["meters"]

        feeder_meter_ids = set(
            meters.loc[
                meters["feeder_id"].astype(str) == str(feeder_id),
                "meter_id"
            ].astype(str)
        )

        result = complaints[
            complaints["consumer_ref"].astype(str).isin(
                feeder_meter_ids
            )
        ]

        return result.to_dict(orient="records")


# Shared repository instance
repository = CSVRepository()
