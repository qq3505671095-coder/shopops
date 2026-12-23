"""ShopOps pipeline orchestration."""

from __future__ import annotations

import json
import os
import time
import unittest
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import duckdb

from .config import PROCESSED, RAW, REPORTS, ROOT, SQL, load_config


def download():
    cfg = load_config()
    src = cfg["source"]
    RAW.mkdir(parents=True, exist_ok=True)

    def fetch(name):
        dest = RAW / name
        if dest.exists() and dest.stat().st_size > 100:
            return name, "cached"
        url = f"https://huggingface.co/datasets/{src['dataset']}/resolve/{src['revision']}/{name}"
        last = None
        for attempt in range(4):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=180) as r:
                    data = r.read()
                tmp = dest.with_suffix(dest.suffix + ".part")
                tmp.write_bytes(data)
                os.replace(tmp, dest)
                return name, f"ok {len(data)} bytes"
            except Exception as exc:
                last = exc
                time.sleep(2 * (attempt + 1))
        return name, f"failed {last!r}"

    with ThreadPoolExecutor(max_workers=4) as pool:
        for name, state in pool.map(fetch, src["files"]):
            print(name, state)


def build_datasets():
    from .prepare import build_datasets as _build

    return _build()


def run_analysis():
    from .analyze import run_analysis as _analyze

    return _analyze()


def run_sql():
    db = PROCESSED / "shopops.duckdb"
    if db.exists():
        db.unlink()
    con = duckdb.connect(str(db))
    def strip_comments(block: str) -> str:
        return "\n".join(line for line in block.splitlines() if not line.strip().startswith("--")).strip()

    for path in [SQL / "01_staging.sql", SQL / "02_marts.sql"]:
        for stmt in [strip_comments(s) for s in path.read_text(encoding="utf-8").split(";")]:
            if stmt:
                con.execute(stmt)
    text = (SQL / "03_queries.sql").read_text(encoding="utf-8")
    blocks = []
    current_name = None
    current = []
    for line in text.splitlines():
        if line.strip().startswith("-- name:"):
            if current_name:
                blocks.append((current_name, "\n".join(current).strip()))
            current_name = line.split(":", 1)[1].strip()
            current = []
        else:
            current.append(line)
    if current_name:
        blocks.append((current_name, "\n".join(current).strip()))
    checks = {}
    REPORTS.mkdir(parents=True, exist_ok=True)
    for name, sql in blocks:
        result = con.execute(sql).df()
        checks[name] = {"rows": int(len(result)), "columns": list(result.columns), "preview": result.head(3).to_dict(orient="records")}
        if len(result) == 0:
            raise RuntimeError(f"SQL check returned no rows: {name}")
    con.close()
    (REPORTS / "sql_checks.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    print(f"executed {len(blocks)} SQL queries; checks saved to reports/sql_checks.json")
    return checks


def build_report():
    from .report import build_report_and_site

    return build_report_and_site()


def run_tests():
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
    return result
