import argparse
import sys

from . import pipeline


def main(argv=None):
    parser = argparse.ArgumentParser(prog="shopops", description="ShopOps · Olist e-commerce operations dashboard")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, help_text in [
        ("download", "download raw Olist CSV files from Hugging Face"),
        ("build", "build order-level and item-level processed tables"),
        ("analyze", "run KPI, cohort, delivery-effect and risk-model analyses"),
        ("sql", "materialise DuckDB marts and run the saved SQL queries"),
        ("report", "build the static dashboard, reports and README"),
        ("test", "run unit tests and data invariants"),
        ("all", "build → analyze → sql → report → test"),
    ]:
        sub.add_parser(name, help=help_text)
    args = parser.parse_args(argv)
    if args.command == "download":
        pipeline.download()
    elif args.command == "build":
        pipeline.build_datasets()
    elif args.command == "analyze":
        pipeline.run_analysis()
    elif args.command == "sql":
        pipeline.run_sql()
    elif args.command == "report":
        pipeline.build_report()
    elif args.command == "test":
        pipeline.run_tests()
    elif args.command == "all":
        pipeline.download()
        pipeline.build_datasets()
        pipeline.run_analysis()
        pipeline.run_sql()
        pipeline.build_report()
        pipeline.run_tests()
    return 0


if __name__ == "__main__":
    sys.exit(main())

