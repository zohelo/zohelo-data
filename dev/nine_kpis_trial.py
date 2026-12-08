"""#3609 section 6.2 trial, read-only: tests/kpi_value_range.sql on production Gold with the nine #3602 KPIs
defined. Deleted before the pull request."""

from __future__ import annotations

from ingestion.common.report import annotate
from warehouse import build


def main() -> None:
    code, results, _tail = build._dbt(
        [
            "dbt",
            "test",
            "--target",
            "prod",
            "--project-dir",
            str(build.PROJECT),
            "--profiles-dir",
            str(build.PROJECT),
            "--select",
            "kpi_value_range",
        ]
    )
    annotate(
        "notice",
        "nine KPIs trial: kpi_value_range",
        {
            "exit": code,
            "results": [
                {"status": r["status"], "failures": r.get("failures"), "message": str(r.get("message"))[:500]}
                for r in results
            ],
        },
    )


if __name__ == "__main__":
    main()
