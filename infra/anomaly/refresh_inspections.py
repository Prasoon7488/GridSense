from pathlib import Path
import os
import subprocess
import tempfile


def refresh():
    root = Path(__file__).resolve().parents[2]
    compose = ["docker", "compose", "--env-file", ".env", "-f", "infra/compose.postgres.yaml",
               "run", "--rm", "-T"]
    subprocess.run([*compose, "inspections"], cwd=root, check=True)
    query = ("COPY (SELECT inspection_id,meter_id,inspected_on,outcome,inspector "
             "FROM public.inspection_labels ORDER BY inspection_id) TO STDOUT WITH CSV HEADER")
    gold = root / "data/gold"
    gold.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=gold, delete=False) as output:
        temporary = Path(output.name)
    try:
        with temporary.open("wb") as output:
            subprocess.run([*compose, "--no-deps", "inspections", "psql", "-Xq",
                            "-v", "ON_ERROR_STOP=1", "-c", query],
                           cwd=root, stdout=output, check=True)
        os.replace(temporary, gold / "inspection_labels.csv")
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    refresh()
