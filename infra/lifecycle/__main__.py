import argparse
import json
from pathlib import Path

from .contracts import Job
from .pipeline import lifecycle, rollback

parser = argparse.ArgumentParser()
parser.add_argument("config", type=Path)
parser.add_argument("--rollback", metavar="EXPECTED_CHAMPION")
args = parser.parse_args()
job = Job.model_validate_json(args.config.read_text())
result = rollback(job, args.rollback) if args.rollback else lifecycle(job)
print(json.dumps(result))
raise SystemExit(2 if result["status"] == "rejected" else 0)
