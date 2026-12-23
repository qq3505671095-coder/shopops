import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
DOCS = ROOT / "docs"
REPORTS = ROOT / "reports"
SQL = ROOT / "sql"


def load_config():
    with open(ROOT / "config.json", "r", encoding="utf-8") as fh:
        return json.load(fh)

