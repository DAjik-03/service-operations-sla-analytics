"""Independent release checks for generated portfolio outputs.

This script does not import the generator. It reloads the persisted CSV files,
recomputes selected metrics, and verifies that the SQL portfolio demonstrates
the advertised analytical constructs.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUTPUTS = ROOT / "outputs"
AS_OF = pd.Timestamp("2026-06-30 23:59:59")
PERIOD_START = pd.Timestamp("2026-04-01")
TOLERANCE = 1e-9


def check(
    results: list[dict[str, object]],
    name: str,
    condition: bool,
    observed: object,
    expected: object,
) -> None:
    results.append(
        {
            "check_name": name,
            "status": "PASS" if condition else "FAIL",
            "observed_value": observed,
            "expected_value": expected,
        }
    )


def close_enough(left: float, right: float, tolerance: float = TOLERANCE) -> bool:
    if pd.isna(left) and pd.isna(right):
        return True
    return bool(np.isclose(float(left), float(right), atol=tolerance, rtol=tolerance))


def main() -> None:
    results: list[dict[str, object]] = []

    customers = pd.read_csv(DATA / "raw" / "customers.csv")
    cases = pd.read_csv(
        DATA / "raw" / "cases.csv",
        parse_dates=["opened_at", "closed_at"],
    )
    interactions = pd.read_csv(DATA / "raw" / "interactions.csv")
    history = pd.read_csv(DATA / "raw" / "case_state_history.csv")
    fact = pd.read_csv(
        DATA / "raw" / "fact_case_lifecycle_reference.csv",
        parse_dates=["opened_at", "closed_at"],
    )
    teams = pd.read_csv(DATA / "reference" / "teams.csv")
    team_output = pd.read_csv(OUTPUTS / "power_bi" / "team_performance.csv")
    driver_output = pd.read_csv(OUTPUTS / "power_bi" / "driver_breakdown.csv")
    reconciliation = pd.read_csv(
        OUTPUTS / "controls" / "backlog_reconciliation.csv"
    )

    check(
        results,
        "source_row_counts",
        len(cases) == 60_000
        and len(customers) == 1_200
        and len(interactions) == 258_750
        and len(history) == 334_721,
        f"{len(customers)}/{len(cases)}/{len(interactions)}/{len(history)}",
        "1200/60000/258750/334721",
    )
    check(
        results,
        "source_primary_keys",
        customers["customer_id"].is_unique
        and cases["case_id"].is_unique
        and interactions["interaction_id"].is_unique
        and history["state_history_id"].is_unique,
        "all unique"
        if customers["customer_id"].is_unique
        and cases["case_id"].is_unique
        and interactions["interaction_id"].is_unique
        and history["state_history_id"].is_unique
        else "duplicate found",
        "all unique",
    )

    case_ids = set(cases["case_id"])
    customer_ids = set(customers["customer_id"])
    orphan_count = (
        (~cases["customer_id"].isin(customer_ids)).sum()
        + (~interactions["case_id"].isin(case_ids)).sum()
        + (~history["case_id"].isin(case_ids)).sum()
    )
    check(
        results,
        "source_join_integrity",
        int(orphan_count) == 0,
        int(orphan_count),
        0,
    )
    check(
        results,
        "fact_case_grain",
        len(fact) == len(cases) and fact["case_id"].is_unique,
        f"{len(fact)} rows / {fact['case_id'].nunique()} distinct",
        "60000 rows / 60000 distinct",
    )

    rate_columns = [
        "response_sla_met",
        "resolution_sla_met",
        "reopened_flag",
        "open_overdue_flag",
    ]
    invalid_rate_cells = sum(
        int((~fact[column].dropna().isin([0, 1])).sum())
        for column in rate_columns
    )
    check(
        results,
        "binary_metrics_bounded",
        invalid_rate_cells == 0,
        invalid_rate_cells,
        0,
    )
    failed_reconciliation = int((reconciliation["variance"] != 0).sum())
    check(
        results,
        "monthly_backlog_reconciliation",
        failed_reconciliation == 0,
        failed_reconciliation,
        0,
    )

    open_period = fact[
        (fact["opened_at"] >= PERIOD_START) & (fact["opened_at"] <= AS_OF)
    ]
    closed_period = fact[
        (fact["closed_at"] >= PERIOD_START) & (fact["closed_at"] <= AS_OF)
    ]
    latest_open = fact[fact["closed_at"].isna()]

    recomputed_rows: list[dict[str, object]] = []
    for team in teams.itertuples(index=False):
        opened_team = open_period[
            open_period["resolution_team_id"] == team.team_id
        ]
        closed_team = closed_period[
            closed_period["resolution_team_id"] == team.team_id
        ]
        backlog_team = latest_open[
            latest_open["resolution_team_id"] == team.team_id
        ]
        recomputed_rows.append(
            {
                "team_id": team.team_id,
                "new_cases": len(opened_team),
                "resolved_cases": len(closed_team),
                "response_sla_compliance": opened_team[
                    "response_sla_met"
                ].mean(),
                "resolution_sla_compliance": closed_team[
                    "resolution_sla_met"
                ].mean(),
                "reopen_rate": opened_team["reopened_flag"].mean(),
                "handoff_rate": (opened_team["handoff_count"] > 0).mean(),
                "open_backlog": len(backlog_team),
                "overdue_backlog": int(backlog_team["open_overdue_flag"].sum()),
                "resolved_credit_exposure_nzd": int(
                    closed_team["resolved_credit_exposure_nzd"].sum()
                ),
                "potential_credit_exposure_nzd": int(
                    backlog_team["open_credit_exposure_nzd"].sum()
                ),
            }
        )

    recomputed = pd.DataFrame(recomputed_rows)
    compared = team_output.merge(
        recomputed,
        on="team_id",
        suffixes=("_output", "_recomputed"),
        validate="one_to_one",
    )
    comparison_columns = [
        "new_cases",
        "resolved_cases",
        "response_sla_compliance",
        "resolution_sla_compliance",
        "reopen_rate",
        "handoff_rate",
        "open_backlog",
        "overdue_backlog",
        "resolved_credit_exposure_nzd",
        "potential_credit_exposure_nzd",
    ]
    team_metric_differences = 0
    team_metric_difference_details: list[str] = []
    for row in compared.itertuples(index=False):
        for column in comparison_columns:
            output_value = getattr(row, f"{column}_output")
            recomputed_value = getattr(row, f"{column}_recomputed")
            if not close_enough(output_value, recomputed_value):
                team_metric_differences += 1
                team_metric_difference_details.append(
                    f"team {row.team_id} {column}: "
                    f"{output_value} vs {recomputed_value}"
                )
    check(
        results,
        "team_output_recalculation",
        team_metric_differences == 0,
        "; ".join(team_metric_difference_details)
        if team_metric_difference_details
        else 0,
        0,
    )

    billing = team_output.loc[
        team_output["team_name"] == "Billing Operations"
    ].iloc[0]
    highest_exposure_team = team_output.sort_values(
        ["commercial_exposure_nzd", "overdue_backlog"],
        ascending=False,
    ).iloc[0]
    check(
        results,
        "priority_team_signal",
        highest_exposure_team["team_name"] == "Billing Operations"
        and int(billing["overdue_backlog"]) == 173,
        (
            f"{highest_exposure_team['team_name']} / "
            f"{int(billing['overdue_backlog'])} overdue"
        ),
        "Billing Operations / 173 overdue",
    )

    billing_drivers = driver_output[
        driver_output["team_name"] == "Billing Operations"
    ]
    top_driver = billing_drivers.sort_values(
        ["overdue_open_cases", "commercial_exposure_nzd"],
        ascending=False,
    ).iloc[0]
    check(
        results,
        "priority_case_type_signal",
        top_driver["case_type"] == "Payment Verification"
        and int(top_driver["overdue_open_cases"]) == 172,
        (
            f"{top_driver['case_type']} / "
            f"{int(top_driver['overdue_open_cases'])} overdue"
        ),
        "Payment Verification / 172 overdue",
    )

    sql_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted((ROOT / "sql").glob("*.sql"))
    ).upper()
    required_constructs = {
        "JOIN": r"\bJOIN\b",
        "CTE": r"\bWITH\s+[A-Z_][A-Z0-9_]*\s+AS\s*\(",
        "WINDOW_OVER": r"\bOVER\s*\(",
        "ROW_NUMBER": r"\bROW_NUMBER\s*\(",
        "LAG": r"\bLAG\s*\(",
        "DENSE_RANK": r"\bDENSE_RANK\s*\(",
        "PERCENTILE_CONT": r"\bPERCENTILE_CONT\s*\(",
        "STAR_SCHEMA": r"\bFACT_CASE_LIFECYCLE\b.*\bDIM_TEAM\b",
    }
    missing_constructs = [
        name
        for name, pattern in required_constructs.items()
        if re.search(pattern, sql_text, flags=re.DOTALL) is None
    ]
    check(
        results,
        "sql_portfolio_coverage",
        not missing_constructs,
        ", ".join(missing_constructs) if missing_constructs else "all present",
        "JOIN, CTE, window functions, star schema",
    )

    result_frame = pd.DataFrame(results)
    output_csv = OUTPUTS / "controls" / "independent_validation_results.csv"
    output_json = OUTPUTS / "controls" / "independent_validation_summary.json"
    result_frame.to_csv(output_csv, index=False)
    summary = {
        "checks": len(result_frame),
        "passed": int((result_frame["status"] == "PASS").sum()),
        "failed": int((result_frame["status"] == "FAIL").sum()),
        "results": results,
    }
    output_json.write_text(
        json.dumps(summary, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    if summary["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
