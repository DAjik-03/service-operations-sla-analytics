"""Generate a reproducible synthetic customer-service operations dataset.

The dataset is intentionally designed around one decision:

    Which service queue is creating the greatest sustained backlog and SLA
    exposure, what is driving it, and should management prioritise staffing,
    routing, or process improvement?

All customers, cases, service events, monetary values, and findings are
synthetic. No real people, companies, or service records are represented.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd


SEED = 20260730
AS_OF = pd.Timestamp("2026-06-30 23:59:59")
START_DATE = pd.Timestamp("2025-01-01")
DEFAULT_CASES = 60_000


@dataclass(frozen=True)
class Paths:
    root: Path

    @property
    def raw(self) -> Path:
        return self.root / "data" / "raw"

    @property
    def reference(self) -> Path:
        return self.root / "data" / "reference"

    @property
    def analysis(self) -> Path:
        return self.root / "outputs" / "analysis"

    @property
    def controls(self) -> Path:
        return self.root / "outputs" / "controls"

    @property
    def power_bi(self) -> Path:
        return self.root / "outputs" / "power_bi"

    @property
    def metadata(self) -> Path:
        return self.root / "outputs" / "metadata"

    def create(self) -> None:
        for directory in (
            self.raw,
            self.reference,
            self.analysis,
            self.controls,
            self.power_bi,
            self.metadata,
        ):
            directory.mkdir(parents=True, exist_ok=True)


TEAM_NAMES = {
    1: "Customer Care",
    2: "Billing Operations",
    3: "Technical Resolution",
    4: "Customer Onboarding",
}

CASE_TEAM = {
    "Access & Login": 1,
    "Account Change": 1,
    "Billing Query": 2,
    "Payment Verification": 2,
    "Technical Incident": 3,
    "Integration Issue": 3,
    "Onboarding Setup": 4,
    "Data Migration": 4,
}

CASE_BASE_WORK_MINUTES = {
    "Access & Login": 180,
    "Account Change": 600,
    "Billing Query": 900,
    "Payment Verification": 1_200,
    "Technical Incident": 1_500,
    "Integration Issue": 3_600,
    "Onboarding Setup": 2_400,
    "Data Migration": 4_800,
}


def _write_csv(frame: pd.DataFrame, path: Path) -> None:
    frame.to_csv(path, index=False, date_format="%Y-%m-%d %H:%M:%S")


def build_teams() -> pd.DataFrame:
    return pd.DataFrame(
        [
            (1, "CC", "Customer Care", "General enquiries and account access", 26),
            (2, "BILL", "Billing Operations", "Billing, payments, and verification", 14),
            (3, "TECH", "Technical Resolution", "Technical incidents and integrations", 22),
            (4, "ONB", "Customer Onboarding", "Setup and data migration", 12),
        ],
        columns=[
            "team_id",
            "team_code",
            "team_name",
            "service_scope",
            "reference_fte",
        ],
    )


def build_customers(rng: np.random.Generator, customer_count: int = 1_200) -> pd.DataFrame:
    segments = rng.choice(
        ["Standard", "Growth", "Enterprise"],
        size=customer_count,
        p=[0.55, 0.30, 0.15],
    )
    regions = rng.choice(
        ["Auckland", "Wellington", "Canterbury", "Waikato", "Other NZ"],
        size=customer_count,
        p=[0.38, 0.23, 0.18, 0.12, 0.09],
    )
    value_medians = {"Standard": 900, "Growth": 3_500, "Enterprise": 14_000}
    monthly_value = np.array(
        [
            round(
                rng.lognormal(mean=np.log(value_medians[segment]), sigma=0.38)
                / 50
            )
            * 50
            for segment in segments
        ],
        dtype=int,
    )
    start_days = rng.integers(0, 1_100, size=customer_count)
    contract_start = pd.Timestamp("2022-01-01") + pd.to_timedelta(start_days, unit="D")

    return pd.DataFrame(
        {
            "customer_id": [f"C{i:05d}" for i in range(1, customer_count + 1)],
            "customer_segment": segments,
            "region": regions,
            "monthly_contract_value_nzd": monthly_value,
            "contract_start_date": contract_start,
            "is_active": 1,
        }
    )


def build_sla_targets() -> pd.DataFrame:
    response_base = {"P1": 15, "P2": 60, "P3": 240, "P4": 480}
    resolution_base = {"P1": 720, "P2": 2_880, "P3": 7_200, "P4": 14_400}
    segment_factor = {"Standard": 1.0, "Growth": 0.8, "Enterprise": 0.6}
    credit_base = {"P1": 500, "P2": 250, "P3": 125, "P4": 50}
    credit_factor = {"Standard": 0.5, "Growth": 1.0, "Enterprise": 1.5}

    rows: list[dict[str, object]] = []
    policy_id = 1
    for year, tightening in ((2025, 1.0), (2026, 0.9)):
        for segment in ("Standard", "Growth", "Enterprise"):
            for priority in ("P1", "P2", "P3", "P4"):
                rows.append(
                    {
                        "sla_policy_id": policy_id,
                        "policy_version": f"SLA-{year}",
                        "customer_segment": segment,
                        "priority": priority,
                        "response_target_minutes": int(
                            round(
                                response_base[priority]
                                * segment_factor[segment]
                                * tightening
                            )
                        ),
                        "resolution_target_minutes": int(
                            round(
                                resolution_base[priority]
                                * segment_factor[segment]
                                * tightening
                            )
                        ),
                        "service_credit_nzd": int(
                            round(
                                credit_base[priority] * credit_factor[segment] / 25
                            )
                            * 25
                        ),
                        "effective_from": pd.Timestamp(f"{year}-01-01"),
                        "effective_to": pd.Timestamp(f"{year}-12-31"),
                    }
                )
                policy_id += 1
    return pd.DataFrame(rows)


def sample_opened_timestamps(
    rng: np.random.Generator, case_count: int
) -> pd.DatetimeIndex:
    dates = pd.date_range(START_DATE, AS_OF.normalize(), freq="D")
    elapsed = np.arange(len(dates), dtype=float)
    weekday_weight = np.where(dates.dayofweek < 5, 1.20, 0.50)
    trend_weight = 1.0 + (elapsed / len(dates)) * 0.18
    seasonal_weight = 1.0 + 0.10 * np.sin(2 * np.pi * elapsed / 365.25)
    weights = weekday_weight * trend_weight * seasonal_weight
    weights = weights / weights.sum()

    chosen_days = rng.choice(len(dates), size=case_count, p=weights)
    hour_choices = np.arange(24)
    hour_weights = np.array(
        [
            0.01,
            0.01,
            0.01,
            0.01,
            0.01,
            0.01,
            0.02,
            0.04,
            0.08,
            0.09,
            0.09,
            0.08,
            0.07,
            0.08,
            0.09,
            0.09,
            0.08,
            0.07,
            0.04,
            0.03,
            0.02,
            0.01,
            0.01,
            0.01,
        ]
    )
    hour_weights = hour_weights / hour_weights.sum()
    hours = rng.choice(hour_choices, size=case_count, p=hour_weights)
    minutes = rng.integers(0, 60, size=case_count)
    seconds = rng.integers(0, 60, size=case_count)
    return pd.DatetimeIndex(
        dates[chosen_days]
        + pd.to_timedelta(hours, unit="h")
        + pd.to_timedelta(minutes, unit="m")
        + pd.to_timedelta(seconds, unit="s")
    )


def build_cases(
    rng: np.random.Generator,
    customers: pd.DataFrame,
    sla_targets: pd.DataFrame,
    case_count: int,
) -> tuple[pd.DataFrame, dict[str, np.ndarray]]:
    opened_at = sample_opened_timestamps(rng, case_count)
    customer_index = rng.integers(0, len(customers), size=case_count)
    customer_ids = customers["customer_id"].to_numpy()[customer_index]
    segments = customers["customer_segment"].to_numpy()[customer_index]
    contract_values = customers["monthly_contract_value_nzd"].to_numpy()[
        customer_index
    ]

    case_types = np.array(
        [
            "Access & Login",
            "Account Change",
            "Billing Query",
            "Payment Verification",
            "Technical Incident",
            "Integration Issue",
            "Onboarding Setup",
            "Data Migration",
        ]
    )
    base_probabilities = np.array([0.16, 0.14, 0.18, 0.10, 0.17, 0.10, 0.09, 0.06])
    selected_types = rng.choice(case_types, size=case_count, p=base_probabilities)

    verification_shock = (
        (opened_at >= pd.Timestamp("2026-02-01"))
        & (rng.random(case_count) < 0.075)
    )
    selected_types[verification_shock] = "Payment Verification"

    priorities = rng.choice(
        ["P1", "P2", "P3", "P4"], size=case_count, p=[0.05, 0.18, 0.57, 0.20]
    )
    technical = np.isin(selected_types, ["Technical Incident", "Integration Issue"])
    priority_upgrade = technical & (rng.random(case_count) < 0.18)
    priorities[priority_upgrade] = rng.choice(
        ["P1", "P2"], size=priority_upgrade.sum(), p=[0.35, 0.65]
    )

    channels = rng.choice(
        ["Email", "Web", "Phone", "Chat"],
        size=case_count,
        p=[0.39, 0.30, 0.17, 0.14],
    )

    resolution_team = np.array([CASE_TEAM[value] for value in selected_types])
    initial_team = resolution_team.copy()
    misroute = rng.random(case_count) < 0.105
    for index in np.flatnonzero(misroute):
        alternatives = [team for team in TEAM_NAMES if team != resolution_team[index]]
        initial_team[index] = rng.choice(alternatives)

    handoff_count = misroute.astype(int)
    complex_handoff_probability = np.where(
        np.isin(selected_types, ["Integration Issue", "Data Migration"]), 0.22, 0.06
    )
    handoff_count += (
        rng.random(case_count) < complex_handoff_probability
    ).astype(int)

    priority_response_factor = {"P1": 0.35, "P2": 0.70, "P3": 1.45, "P4": 2.50}
    team_response_factor = {1: 0.85, 2: 1.05, 3: 0.95, 4: 1.10}
    segment_response_factor = {"Standard": 1.08, "Growth": 0.95, "Enterprise": 0.82}

    response_minutes = np.array(
        [
            30
            * priority_response_factor[priorities[i]]
            * team_response_factor[resolution_team[i]]
            * segment_response_factor[segments[i]]
            for i in range(case_count)
        ]
    )
    response_minutes *= rng.lognormal(mean=0, sigma=0.52, size=case_count)

    shock_mask = (
        (selected_types == "Payment Verification")
        & (opened_at >= pd.Timestamp("2026-02-01"))
    )
    response_minutes[shock_mask] *= 1.85
    response_minutes = np.maximum(2, np.rint(response_minutes)).astype(int)

    priority_work_factor = {"P1": 0.58, "P2": 0.78, "P3": 1.00, "P4": 1.18}
    segment_work_factor = {"Standard": 1.05, "Growth": 0.96, "Enterprise": 0.88}
    work_minutes = np.array(
        [
            CASE_BASE_WORK_MINUTES[selected_types[i]]
            * priority_work_factor[priorities[i]]
            * segment_work_factor[segments[i]]
            for i in range(case_count)
        ]
    )
    work_minutes *= rng.lognormal(mean=0, sigma=0.60, size=case_count)
    work_minutes *= 1 + handoff_count * 0.20

    work_minutes[
        (selected_types == "Billing Query")
        & (opened_at >= pd.Timestamp("2026-02-01"))
    ] *= 1.20
    work_minutes[shock_mask] *= 3.20

    stalled = shock_mask & (rng.random(case_count) < 0.22)
    work_minutes[stalled] += rng.integers(
        10 * 24 * 60, 45 * 24 * 60, size=stalled.sum()
    )

    wait_probability = np.select(
        [
            np.isin(selected_types, ["Payment Verification", "Account Change"]),
            np.isin(selected_types, ["Integration Issue", "Data Migration"]),
        ],
        [0.52, 0.36],
        default=0.18,
    )
    has_wait = rng.random(case_count) < wait_probability
    wait_minutes = np.zeros(case_count, dtype=int)
    wait_minutes[has_wait] = np.rint(
        rng.gamma(shape=2.0, scale=480, size=has_wait.sum())
    ).astype(int)

    reopen_probability = np.full(case_count, 0.045)
    reopen_probability[np.isin(selected_types, ["Integration Issue", "Data Migration"])] = 0.10
    reopen_probability[selected_types == "Payment Verification"] = 0.09
    reopen_probability[shock_mask] = 0.22
    reopened = rng.random(case_count) < reopen_probability
    rework_minutes = np.zeros(case_count, dtype=int)
    rework_minutes[reopened] = np.rint(
        work_minutes[reopened] * rng.uniform(0.25, 0.65, size=reopened.sum())
    ).astype(int)
    reopen_gap_minutes = np.zeros(case_count, dtype=int)
    reopen_gap_minutes[reopened] = rng.integers(
        6 * 60, 72 * 60, size=reopened.sum()
    )

    work_minutes = np.maximum(15, np.rint(work_minutes)).astype(int)
    total_active_minutes = response_minutes + work_minutes + rework_minutes
    calendar_to_resolution = (
        total_active_minutes + wait_minutes + reopen_gap_minutes
    )

    first_response_at = opened_at + pd.to_timedelta(response_minutes, unit="m")
    first_resolution_at = opened_at + pd.to_timedelta(
        response_minutes + work_minutes + wait_minutes, unit="m"
    )
    final_resolution_at = opened_at + pd.to_timedelta(
        calendar_to_resolution, unit="m"
    )
    close_delay = rng.integers(30, 241, size=case_count)
    closed_at_full = final_resolution_at + pd.to_timedelta(close_delay, unit="m")
    is_closed = closed_at_full <= AS_OF

    policy_lookup = {
        (
            row.effective_from.year,
            row.customer_segment,
            row.priority,
        ): (
            row.sla_policy_id,
            row.response_target_minutes,
            row.resolution_target_minutes,
            row.service_credit_nzd,
        )
        for row in sla_targets.itertuples(index=False)
    }
    policy_values = [
        policy_lookup[(opened_at[i].year, segments[i], priorities[i])]
        for i in range(case_count)
    ]
    policy_id = np.array([value[0] for value in policy_values], dtype=int)
    response_target = np.array([value[1] for value in policy_values], dtype=int)
    resolution_target = np.array([value[2] for value in policy_values], dtype=int)
    service_credit = np.array([value[3] for value in policy_values], dtype=int)

    response_observed = first_response_at <= AS_OF
    response_sla_met = response_observed & (response_minutes <= response_target)
    resolution_sla_met = is_closed & (total_active_minutes <= resolution_target)

    estimated_csat = (
        4.55
        - (~response_sla_met).astype(float) * 0.35
        - (is_closed & ~resolution_sla_met).astype(float) * 0.65
        - reopened.astype(float) * 0.55
        - (handoff_count > 0).astype(float) * 0.18
        + rng.normal(0, 0.55, size=case_count)
    )
    csat_score = np.where(
        is_closed & (rng.random(case_count) < 0.62),
        np.clip(np.rint(estimated_csat), 1, 5),
        np.nan,
    )
    escalated = (
        (priorities == "P1")
        | (handoff_count > 1)
        | (is_closed & ~resolution_sla_met & (rng.random(case_count) < 0.32))
    )

    cases = pd.DataFrame(
        {
            "case_id": [f"CASE-{i:07d}" for i in range(1, case_count + 1)],
            "customer_id": customer_ids,
            "opened_at": opened_at,
            "channel": channels,
            "priority": priorities,
            "case_type": selected_types,
            "initial_team_id": initial_team,
            "current_team_id": resolution_team,
            "current_status": np.where(is_closed, "Closed", "In Progress"),
            "closed_at": pd.Series(closed_at_full).where(is_closed),
            "csat_score": csat_score,
            "is_escalated": escalated.astype(int),
        }
    )

    truth = {
        "segments": segments,
        "contract_values": contract_values,
        "resolution_team": resolution_team,
        "handoff_count": handoff_count,
        "response_minutes": response_minutes,
        "work_minutes": work_minutes,
        "wait_minutes": wait_minutes,
        "reopened": reopened.astype(int),
        "rework_minutes": rework_minutes,
        "reopen_gap_minutes": reopen_gap_minutes,
        "total_active_minutes": total_active_minutes,
        "first_response_at": first_response_at.to_numpy(),
        "first_resolution_at": first_resolution_at.to_numpy(),
        "final_resolution_at": final_resolution_at.to_numpy(),
        "closed_at_full": closed_at_full.to_numpy(),
        "is_closed": is_closed,
        "policy_id": policy_id,
        "response_target": response_target,
        "resolution_target": resolution_target,
        "service_credit": service_credit,
        "response_sla_met": response_sla_met.astype(int),
        "resolution_sla_met": resolution_sla_met.astype(int),
        "stalled": stalled.astype(int),
    }
    return cases, truth


def build_state_history(
    cases: pd.DataFrame, truth: dict[str, np.ndarray]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows: list[dict[str, object]] = []
    current_status: list[str] = []
    current_team: list[int] = []
    history_id = 1

    for i, case in enumerate(cases.itertuples(index=False)):
        opened = pd.Timestamp(case.opened_at)
        response_at = pd.Timestamp(truth["first_response_at"][i])
        first_resolved = pd.Timestamp(truth["first_resolution_at"][i])
        final_resolved = pd.Timestamp(truth["final_resolution_at"][i])
        closed_full = pd.Timestamp(truth["closed_at_full"][i])
        initial_team = int(case.initial_team_id)
        resolution_team = int(truth["resolution_team"][i])
        work = int(truth["work_minutes"][i])
        wait = int(truth["wait_minutes"][i])
        reopened = bool(truth["reopened"][i])
        rework = int(truth["rework_minutes"][i])
        reopen_gap = int(truth["reopen_gap_minutes"][i])

        first_work = max(5, int(work * 0.38))
        remaining_work = max(5, work - first_work)
        work_start = response_at
        first_work_end = work_start + pd.Timedelta(minutes=first_work)

        segments: list[tuple[str, int, pd.Timestamp, pd.Timestamp | None]] = [
            ("Open", initial_team, opened, response_at)
        ]

        if initial_team != resolution_team:
            handoff_at = work_start + pd.Timedelta(minutes=max(5, int(first_work * 0.35)))
            segments.append(("In Progress", initial_team, work_start, handoff_at))
            segments.append(("In Progress", resolution_team, handoff_at, first_work_end))
        else:
            segments.append(("In Progress", resolution_team, work_start, first_work_end))

        if wait > 0:
            wait_end = first_work_end + pd.Timedelta(minutes=wait)
            segments.append(("Waiting on Customer", resolution_team, first_work_end, wait_end))
        else:
            wait_end = first_work_end

        first_resolution_start = wait_end + pd.Timedelta(minutes=remaining_work)
        segments.append(
            ("In Progress", resolution_team, wait_end, first_resolution_start)
        )

        if reopened:
            reopen_at = first_resolution_start + pd.Timedelta(minutes=reopen_gap)
            segments.append(
                ("Resolved", resolution_team, first_resolution_start, reopen_at)
            )
            rework_start = reopen_at + pd.Timedelta(minutes=30)
            segments.append(("Reopened", resolution_team, reopen_at, rework_start))
            segments.append(
                (
                    "In Progress",
                    resolution_team,
                    rework_start,
                    rework_start + pd.Timedelta(minutes=rework),
                )
            )

        final_resolution_start = final_resolved
        segments.append(
            ("Resolved", resolution_team, final_resolution_start, closed_full)
        )
        segments.append(("Closed", resolution_team, closed_full, None))

        case_current_status = "Open"
        case_current_team = initial_team
        for status, team, valid_from, valid_to in segments:
            if valid_from > AS_OF:
                break
            clipped_to = valid_to
            if clipped_to is None or clipped_to > AS_OF:
                clipped_to = None
                case_current_status = status
                case_current_team = team
            else:
                case_current_status = status
                case_current_team = team

            rows.append(
                {
                    "state_history_id": history_id,
                    "case_id": case.case_id,
                    "status": status,
                    "team_id": team,
                    "valid_from": valid_from,
                    "valid_to": clipped_to,
                }
            )
            history_id += 1
            if clipped_to is None:
                break

        current_status.append(case_current_status)
        current_team.append(case_current_team)

    history = pd.DataFrame(rows)
    updated_cases = cases.copy()
    updated_cases["current_status"] = current_status
    updated_cases["current_team_id"] = current_team
    updated_cases.loc[updated_cases["current_status"] != "Closed", "closed_at"] = pd.NaT
    return history, updated_cases


def build_interactions(
    rng: np.random.Generator,
    cases: pd.DataFrame,
    truth: dict[str, np.ndarray],
) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    interaction_id = 1

    for i, case in enumerate(cases.itertuples(index=False)):
        opened = pd.Timestamp(case.opened_at)
        first_response = pd.Timestamp(truth["first_response_at"][i])
        final_resolution = pd.Timestamp(truth["final_resolution_at"][i])
        resolution_team = int(truth["resolution_team"][i])
        end_at = min(final_resolution, AS_OF)

        def add_interaction(
            timestamp: pd.Timestamp,
            team_id: int,
            interaction_type: str,
            handling_minutes: int,
        ) -> None:
            nonlocal interaction_id
            if timestamp > AS_OF:
                return
            rows.append(
                {
                    "interaction_id": interaction_id,
                    "case_id": case.case_id,
                    "interaction_at": timestamp,
                    "team_id": team_id,
                    "channel": case.channel,
                    "interaction_type": interaction_type,
                    "handling_minutes": handling_minutes,
                }
            )
            interaction_id += 1

        add_interaction(
            opened + pd.Timedelta(minutes=1),
            int(case.initial_team_id),
            "Automated Acknowledgement",
            0,
        )
        add_interaction(
            first_response,
            int(case.initial_team_id),
            "Agent Response",
            int(rng.integers(6, 26)),
        )

        if int(truth["handoff_count"][i]) > 0:
            midpoint = opened + (end_at - opened) * 0.25
            for handoff_number in range(int(truth["handoff_count"][i])):
                add_interaction(
                    midpoint + pd.Timedelta(minutes=handoff_number * 20),
                    resolution_team,
                    "Internal Handoff Note",
                    int(rng.integers(5, 19)),
                )

        if int(truth["wait_minutes"][i]) > 0:
            add_interaction(
                opened + (end_at - opened) * 0.45,
                resolution_team,
                "Customer Reply",
                int(rng.integers(3, 14)),
            )

        update_count = min(
            3, int(max(0, truth["work_minutes"][i] // (24 * 60)))
        )
        for update_number in range(update_count):
            fraction = 0.55 + update_number * 0.10
            add_interaction(
                opened + (end_at - opened) * min(fraction, 0.86),
                resolution_team,
                "Agent Update",
                int(rng.integers(8, 31)),
            )

        if final_resolution <= AS_OF:
            add_interaction(
                final_resolution,
                resolution_team,
                "Resolution Message",
                int(rng.integers(5, 16)),
            )

        if bool(truth["reopened"][i]):
            reopen_at = pd.Timestamp(truth["first_resolution_at"][i]) + pd.Timedelta(
                minutes=int(truth["reopen_gap_minutes"][i])
            )
            add_interaction(
                reopen_at,
                resolution_team,
                "Reopen Contact",
                int(rng.integers(10, 31)),
            )

    return pd.DataFrame(rows)


def build_fact_case_lifecycle(
    cases: pd.DataFrame,
    customers: pd.DataFrame,
    history: pd.DataFrame,
    interactions: pd.DataFrame,
    truth: dict[str, np.ndarray],
) -> pd.DataFrame:
    durations = history.copy()
    durations["effective_to"] = durations["valid_to"].fillna(AS_OF)
    durations["duration_minutes"] = (
        durations["effective_to"] - durations["valid_from"]
    ).dt.total_seconds() / 60
    active = durations[
        durations["status"].isin(["Open", "In Progress", "Reopened"])
    ]
    active_by_case = active.groupby("case_id")["duration_minutes"].sum()
    max_active_state_by_case = active.groupby("case_id")["duration_minutes"].max()
    interaction_count = interactions.groupby("case_id").size()
    team_count = history.groupby("case_id")["team_id"].nunique()

    customer_fields = customers.set_index("customer_id")[
        ["customer_segment", "region", "monthly_contract_value_nzd"]
    ]
    fact = cases.join(customer_fields, on="customer_id")
    fact["resolution_team_id"] = truth["resolution_team"]
    fact["sla_policy_id"] = truth["policy_id"]
    fact["first_agent_response_at"] = pd.to_datetime(truth["first_response_at"])
    fact.loc[
        fact["first_agent_response_at"] > AS_OF, "first_agent_response_at"
    ] = pd.NaT
    fact["final_resolved_at"] = pd.to_datetime(truth["final_resolution_at"])
    fact.loc[fact["current_status"] != "Closed", "final_resolved_at"] = pd.NaT
    fact["response_minutes"] = truth["response_minutes"]
    fact["active_resolution_minutes"] = fact["case_id"].map(active_by_case).round().astype(int)
    fact["max_active_state_minutes"] = (
        fact["case_id"].map(max_active_state_by_case).fillna(0).round().astype(int)
    )
    fact["waiting_minutes"] = truth["wait_minutes"]
    fact["interaction_count"] = fact["case_id"].map(interaction_count).fillna(0).astype(int)
    fact["teams_touched"] = fact["case_id"].map(team_count).fillna(1).astype(int)
    fact["handoff_count"] = truth["handoff_count"]
    fact["reopened_flag"] = truth["reopened"]
    fact["response_target_minutes"] = truth["response_target"]
    fact["resolution_target_minutes"] = truth["resolution_target"]
    fact["response_sla_met"] = truth["response_sla_met"]
    fact["resolution_sla_met"] = np.where(
        fact["current_status"] == "Closed", truth["resolution_sla_met"], np.nan
    )
    fact["open_overdue_flag"] = (
        (fact["current_status"] != "Closed")
        & (fact["active_resolution_minutes"] > fact["resolution_target_minutes"])
    ).astype(int)
    fact["resolved_credit_exposure_nzd"] = np.where(
        (fact["current_status"] == "Closed") & (truth["resolution_sla_met"] == 0),
        truth["service_credit"],
        0,
    )
    fact["open_credit_exposure_nzd"] = np.where(
        fact["open_overdue_flag"] == 1, truth["service_credit"], 0
    )
    # Operationally observable control signal: at least one uninterrupted active
    # state lasted six days. This can be reproduced from status history in SQL.
    fact["stalled_process_flag"] = (
        fact["max_active_state_minutes"] >= 6 * 24 * 60
    ).astype(int)
    fact["opened_date"] = fact["opened_at"].dt.normalize()
    fact["opened_month"] = fact["opened_at"].dt.to_period("M").astype(str)
    fact["closed_month"] = fact["closed_at"].dt.to_period("M").astype(str)

    ordered_columns = [
        "case_id",
        "customer_id",
        "customer_segment",
        "region",
        "monthly_contract_value_nzd",
        "opened_at",
        "opened_date",
        "opened_month",
        "closed_at",
        "closed_month",
        "first_agent_response_at",
        "final_resolved_at",
        "channel",
        "priority",
        "case_type",
        "initial_team_id",
        "resolution_team_id",
        "current_team_id",
        "current_status",
        "sla_policy_id",
        "response_target_minutes",
        "resolution_target_minutes",
        "response_minutes",
        "active_resolution_minutes",
        "max_active_state_minutes",
        "waiting_minutes",
        "interaction_count",
        "teams_touched",
        "handoff_count",
        "reopened_flag",
        "response_sla_met",
        "resolution_sla_met",
        "open_overdue_flag",
        "resolved_credit_exposure_nzd",
        "open_credit_exposure_nzd",
        "csat_score",
        "is_escalated",
        "stalled_process_flag",
    ]
    return fact[ordered_columns]


def build_backlog_daily(
    fact: pd.DataFrame, teams: pd.DataFrame
) -> pd.DataFrame:
    dates = pd.date_range(START_DATE, AS_OF.normalize(), freq="D")
    rows: list[dict[str, object]] = []
    opened_values = fact["opened_at"]
    closed_values = fact["closed_at"]

    for snapshot_date in dates:
        end_of_day = snapshot_date + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)
        mask = (opened_values <= end_of_day) & (
            closed_values.isna() | (closed_values > end_of_day)
        )
        open_cases = fact.loc[mask]
        by_team = open_cases.groupby("resolution_team_id").agg(
            open_backlog=("case_id", "nunique"),
            overdue_backlog=("open_overdue_flag", "sum"),
            potential_credit_exposure_nzd=("open_credit_exposure_nzd", "sum"),
        )
        for team in teams.itertuples(index=False):
            values = by_team.loc[team.team_id] if team.team_id in by_team.index else None
            rows.append(
                {
                    "snapshot_date": snapshot_date,
                    "team_id": team.team_id,
                    "team_name": team.team_name,
                    "open_backlog": 0 if values is None else int(values.open_backlog),
                    "overdue_backlog": 0
                    if values is None
                    else int(values.overdue_backlog),
                    "potential_credit_exposure_nzd": 0
                    if values is None
                    else int(values.potential_credit_exposure_nzd),
                }
            )
    return pd.DataFrame(rows)


def build_current_backlog_aging(
    fact: pd.DataFrame, teams: pd.DataFrame
) -> pd.DataFrame:
    open_cases = fact[fact["current_status"] != "Closed"].copy()
    open_cases["active_age_days"] = open_cases["active_resolution_minutes"] / (24 * 60)
    bins = [-0.001, 1, 3, 7, 14, np.inf]
    labels = ["0-1 days", "2-3 days", "4-7 days", "8-14 days", "15+ days"]
    open_cases["aging_bucket"] = pd.cut(
        open_cases["active_age_days"], bins=bins, labels=labels
    )
    grouped = (
        open_cases.groupby(
            ["current_team_id", "priority", "aging_bucket"], observed=False
        )
        .agg(
            open_cases=("case_id", "nunique"),
            overdue_cases=("open_overdue_flag", "sum"),
            potential_credit_exposure_nzd=("open_credit_exposure_nzd", "sum"),
        )
        .reset_index()
        .rename(columns={"current_team_id": "team_id"})
    )
    return grouped.merge(
        teams[["team_id", "team_name"]], on="team_id", how="left"
    )[
        [
            "team_id",
            "team_name",
            "priority",
            "aging_bucket",
            "open_cases",
            "overdue_cases",
            "potential_credit_exposure_nzd",
        ]
    ]


def build_monthly_operations(
    fact: pd.DataFrame, backlog_daily: pd.DataFrame, teams: pd.DataFrame
) -> pd.DataFrame:
    months = pd.period_range(START_DATE, AS_OF, freq="M")
    rows: list[dict[str, object]] = []

    for period in months:
        month_start = period.start_time
        month_end = min(period.end_time, AS_OF)
        for team in teams.itertuples(index=False):
            opened = fact[
                (fact["opened_at"] >= month_start)
                & (fact["opened_at"] <= month_end)
                & (fact["resolution_team_id"] == team.team_id)
            ]
            closed = fact[
                fact["closed_at"].notna()
                & (fact["closed_at"] >= month_start)
                & (fact["closed_at"] <= month_end)
                & (fact["resolution_team_id"] == team.team_id)
            ]
            snapshot_rows = backlog_daily[
                (backlog_daily["snapshot_date"] <= month_end.normalize())
                & (backlog_daily["team_id"] == team.team_id)
            ]
            ending = int(snapshot_rows.iloc[-1]["open_backlog"]) if len(snapshot_rows) else 0
            prior_rows = backlog_daily[
                (backlog_daily["snapshot_date"] < month_start.normalize())
                & (backlog_daily["team_id"] == team.team_id)
            ]
            opening = int(prior_rows.iloc[-1]["open_backlog"]) if len(prior_rows) else 0

            rows.append(
                {
                    "month": str(period),
                    "team_id": team.team_id,
                    "team_name": team.team_name,
                    "opening_backlog": opening,
                    "new_cases": int(opened["case_id"].nunique()),
                    "resolved_cases": int(closed["case_id"].nunique()),
                    "ending_backlog": ending,
                    "backlog_change": ending - opening,
                    "response_sla_compliance": opened["response_sla_met"].mean()
                    if len(opened)
                    else np.nan,
                    "resolution_sla_compliance": closed["resolution_sla_met"].mean()
                    if len(closed)
                    else np.nan,
                    "reopen_rate": opened["reopened_flag"].mean()
                    if len(opened)
                    else np.nan,
                    "handoff_rate": opened["handoff_count"].gt(0).mean()
                    if len(opened)
                    else np.nan,
                    "resolved_credit_exposure_nzd": int(
                        closed["resolved_credit_exposure_nzd"].sum()
                    ),
                    "median_active_resolution_hours": closed[
                        "active_resolution_minutes"
                    ].median()
                    / 60
                    if len(closed)
                    else np.nan,
                    "p90_active_resolution_hours": closed[
                        "active_resolution_minutes"
                    ].quantile(0.90)
                    / 60
                    if len(closed)
                    else np.nan,
                }
            )
    return pd.DataFrame(rows)


def build_team_performance(
    fact: pd.DataFrame, backlog_daily: pd.DataFrame, teams: pd.DataFrame
) -> pd.DataFrame:
    window_start = pd.Timestamp("2026-04-01")
    opened = fact[fact["opened_at"] >= window_start]
    closed = fact[fact["closed_at"].notna() & (fact["closed_at"] >= window_start)]
    current_backlog = backlog_daily[
        backlog_daily["snapshot_date"] == AS_OF.normalize()
    ][
        [
            "team_id",
            "open_backlog",
            "overdue_backlog",
            "potential_credit_exposure_nzd",
        ]
    ]

    rows: list[dict[str, object]] = []
    for team in teams.itertuples(index=False):
        team_opened = opened[opened["resolution_team_id"] == team.team_id]
        team_closed = closed[closed["resolution_team_id"] == team.team_id]
        backlog = current_backlog[current_backlog["team_id"] == team.team_id].iloc[0]
        rows.append(
            {
                "team_id": team.team_id,
                "team_name": team.team_name,
                "new_cases": int(team_opened["case_id"].nunique()),
                "resolved_cases": int(team_closed["case_id"].nunique()),
                "response_sla_compliance": team_opened["response_sla_met"].mean(),
                "resolution_sla_compliance": team_closed[
                    "resolution_sla_met"
                ].mean(),
                "median_resolution_hours": team_closed[
                    "active_resolution_minutes"
                ].median()
                / 60,
                "p90_resolution_hours": team_closed[
                    "active_resolution_minutes"
                ].quantile(0.90)
                / 60,
                "reopen_rate": team_opened["reopened_flag"].mean(),
                "handoff_rate": team_opened["handoff_count"].gt(0).mean(),
                "open_backlog": int(backlog["open_backlog"]),
                "overdue_backlog": int(backlog["overdue_backlog"]),
                "resolved_credit_exposure_nzd": int(
                    team_closed["resolved_credit_exposure_nzd"].sum()
                ),
                "potential_credit_exposure_nzd": int(
                    backlog["potential_credit_exposure_nzd"]
                ),
                "average_csat": team_closed["csat_score"].mean(),
            }
        )
    performance = pd.DataFrame(rows)
    performance["commercial_exposure_nzd"] = (
        performance["resolved_credit_exposure_nzd"]
        + performance["potential_credit_exposure_nzd"]
    )
    return performance


def build_driver_breakdown(
    fact: pd.DataFrame, teams: pd.DataFrame
) -> pd.DataFrame:
    window_start = pd.Timestamp("2026-04-01")
    window = fact[fact["opened_at"] >= window_start].copy()
    rows = (
        window.groupby(["resolution_team_id", "case_type"])
        .agg(
            cases=("case_id", "nunique"),
            response_sla_compliance=("response_sla_met", "mean"),
            resolution_sla_compliance=("resolution_sla_met", "mean"),
            reopen_rate=("reopened_flag", "mean"),
            handoff_rate=("handoff_count", lambda values: values.gt(0).mean()),
            stalled_process_rate=("stalled_process_flag", "mean"),
            median_resolution_hours=("active_resolution_minutes", "median"),
            p90_resolution_hours=(
                "active_resolution_minutes",
                lambda values: values.quantile(0.90),
            ),
            open_cases=("current_status", lambda values: (values != "Closed").sum()),
            overdue_open_cases=("open_overdue_flag", "sum"),
            resolved_credit_exposure_nzd=("resolved_credit_exposure_nzd", "sum"),
            potential_credit_exposure_nzd=("open_credit_exposure_nzd", "sum"),
        )
        .reset_index()
        .rename(columns={"resolution_team_id": "team_id"})
    )
    rows["median_resolution_hours"] /= 60
    rows["p90_resolution_hours"] /= 60
    rows["commercial_exposure_nzd"] = (
        rows["resolved_credit_exposure_nzd"]
        + rows["potential_credit_exposure_nzd"]
    )
    return rows.merge(teams[["team_id", "team_name"]], on="team_id", how="left")[
        [
            "team_id",
            "team_name",
            "case_type",
            "cases",
            "open_cases",
            "overdue_open_cases",
            "response_sla_compliance",
            "resolution_sla_compliance",
            "reopen_rate",
            "handoff_rate",
            "stalled_process_rate",
            "median_resolution_hours",
            "p90_resolution_hours",
            "resolved_credit_exposure_nzd",
            "potential_credit_exposure_nzd",
            "commercial_exposure_nzd",
        ]
    ]


def build_kpi_summary(
    fact: pd.DataFrame, team_performance: pd.DataFrame
) -> pd.DataFrame:
    window_start = pd.Timestamp("2026-04-01")
    opened = fact[fact["opened_at"] >= window_start]
    closed = fact[fact["closed_at"].notna() & (fact["closed_at"] >= window_start)]
    metrics = [
        (
            "Response SLA compliance",
            float(opened["response_sla_met"].mean()),
            "rate",
            "Cases opened Apr-Jun 2026",
        ),
        (
            "Resolution SLA compliance",
            float(closed["resolution_sla_met"].mean()),
            "rate",
            "Cases closed Apr-Jun 2026",
        ),
        (
            "Open backlog",
            int(team_performance["open_backlog"].sum()),
            "count",
            "As at 2026-06-30 23:59 NZST",
        ),
        (
            "Overdue backlog",
            int(team_performance["overdue_backlog"].sum()),
            "count",
            "Open cases beyond active resolution target",
        ),
        (
            "P90 active resolution time",
            float(closed["active_resolution_minutes"].quantile(0.90) / 60),
            "hours",
            "Cases closed Apr-Jun 2026",
        ),
        (
            "Reopen rate",
            float(opened["reopened_flag"].mean()),
            "rate",
            "Cases opened Apr-Jun 2026",
        ),
        (
            "Commercial SLA exposure",
            int(team_performance["commercial_exposure_nzd"].sum()),
            "NZD",
            "Resolved and open overdue cases, Apr-Jun 2026/current",
        ),
    ]
    return pd.DataFrame(metrics, columns=["metric", "value", "unit", "scope"])


def build_reconciliation(
    monthly: pd.DataFrame,
) -> pd.DataFrame:
    controls = monthly[
        [
            "month",
            "team_id",
            "team_name",
            "opening_backlog",
            "new_cases",
            "resolved_cases",
            "ending_backlog",
        ]
    ].copy()
    controls["expected_ending_backlog"] = (
        controls["opening_backlog"]
        + controls["new_cases"]
        - controls["resolved_cases"]
    )
    controls["variance"] = (
        controls["ending_backlog"] - controls["expected_ending_backlog"]
    )
    controls["control_status"] = np.where(
        controls["variance"] == 0, "PASS", "FAIL"
    )
    return controls


def validate_outputs(
    customers: pd.DataFrame,
    teams: pd.DataFrame,
    sla_targets: pd.DataFrame,
    cases: pd.DataFrame,
    interactions: pd.DataFrame,
    history: pd.DataFrame,
    fact: pd.DataFrame,
    reconciliation: pd.DataFrame,
) -> list[dict[str, object]]:
    checks = [
        (
            "customer_primary_key",
            customers["customer_id"].is_unique and customers["customer_id"].notna().all(),
            len(customers),
        ),
        (
            "team_primary_key",
            teams["team_id"].is_unique and teams["team_id"].notna().all(),
            len(teams),
        ),
        (
            "sla_policy_primary_key",
            sla_targets["sla_policy_id"].is_unique,
            len(sla_targets),
        ),
        ("case_primary_key", cases["case_id"].is_unique, len(cases)),
        (
            "interaction_primary_key",
            interactions["interaction_id"].is_unique,
            len(interactions),
        ),
        (
            "state_history_primary_key",
            history["state_history_id"].is_unique,
            len(history),
        ),
        (
            "case_customer_join",
            cases["customer_id"].isin(customers["customer_id"]).all(),
            int((~cases["customer_id"].isin(customers["customer_id"])).sum()),
        ),
        (
            "interaction_case_join",
            interactions["case_id"].isin(cases["case_id"]).all(),
            int((~interactions["case_id"].isin(cases["case_id"])).sum()),
        ),
        (
            "history_case_join",
            history["case_id"].isin(cases["case_id"]).all(),
            int((~history["case_id"].isin(cases["case_id"])).sum()),
        ),
        (
            "fact_case_grain",
            len(fact) == fact["case_id"].nunique() == len(cases),
            len(fact),
        ),
        (
            "rates_bounded",
            fact["response_sla_met"].between(0, 1).all()
            and fact["resolution_sla_met"].dropna().between(0, 1).all(),
            0,
        ),
        (
            "backlog_reconciliation",
            (reconciliation["variance"] == 0).all(),
            int(reconciliation["variance"].abs().sum()),
        ),
    ]
    return [
        {
            "check_name": name,
            "status": "PASS" if passed else "FAIL",
            "observed_value": observed,
        }
        for name, passed, observed in checks
    ]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--cases",
        type=int,
        default=DEFAULT_CASES,
        help="Number of synthetic cases to generate.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Project root.",
    )
    args = parser.parse_args()

    paths = Paths(args.root.resolve())
    paths.create()
    rng = np.random.default_rng(SEED)

    teams = build_teams()
    customers = build_customers(rng)
    sla_targets = build_sla_targets()
    cases, truth = build_cases(rng, customers, sla_targets, args.cases)
    history, cases = build_state_history(cases, truth)
    interactions = build_interactions(rng, cases, truth)
    fact = build_fact_case_lifecycle(
        cases, customers, history, interactions, truth
    )
    backlog_daily = build_backlog_daily(fact, teams)
    backlog_aging = build_current_backlog_aging(fact, teams)
    monthly = build_monthly_operations(fact, backlog_daily, teams)
    team_performance = build_team_performance(fact, backlog_daily, teams)
    drivers = build_driver_breakdown(fact, teams)
    kpis = build_kpi_summary(fact, team_performance)
    reconciliation = build_reconciliation(monthly)
    validation = validate_outputs(
        customers,
        teams,
        sla_targets,
        cases,
        interactions,
        history,
        fact,
        reconciliation,
    )

    _write_csv(customers, paths.raw / "customers.csv")
    _write_csv(teams, paths.reference / "teams.csv")
    _write_csv(sla_targets, paths.reference / "sla_targets.csv")
    _write_csv(cases, paths.raw / "cases.csv")
    _write_csv(interactions, paths.raw / "interactions.csv")
    _write_csv(history, paths.raw / "case_state_history.csv")
    _write_csv(fact, paths.raw / "fact_case_lifecycle_reference.csv")

    _write_csv(kpis, paths.power_bi / "kpi_summary.csv")
    _write_csv(monthly, paths.power_bi / "monthly_operations.csv")
    _write_csv(team_performance, paths.power_bi / "team_performance.csv")
    _write_csv(backlog_daily, paths.power_bi / "backlog_daily.csv")
    _write_csv(backlog_aging, paths.power_bi / "backlog_aging.csv")
    _write_csv(drivers, paths.power_bi / "driver_breakdown.csv")
    _write_csv(reconciliation, paths.controls / "backlog_reconciliation.csv")
    _write_csv(pd.DataFrame(validation), paths.controls / "validation_results.csv")

    top_team = team_performance.sort_values(
        ["commercial_exposure_nzd", "overdue_backlog"], ascending=False
    ).iloc[0]
    top_driver = drivers.sort_values(
        ["commercial_exposure_nzd", "overdue_open_cases"], ascending=False
    ).iloc[0]
    summary = {
        "dataset_type": "synthetic",
        "seed": SEED,
        "as_of": AS_OF.isoformat(),
        "source_rows": {
            "customers": len(customers),
            "teams": len(teams),
            "sla_targets": len(sla_targets),
            "cases": len(cases),
            "interactions": len(interactions),
            "case_state_history": len(history),
        },
        "primary_decision_signal": {
            "priority_team": top_team["team_name"],
            "priority_case_type": top_driver["case_type"],
            "commercial_exposure_nzd": int(top_team["commercial_exposure_nzd"]),
            "overdue_backlog": int(top_team["overdue_backlog"]),
        },
        "validation": {
            "checks": len(validation),
            "passed": sum(row["status"] == "PASS" for row in validation),
            "failed": sum(row["status"] == "FAIL" for row in validation),
        },
    }
    (paths.metadata / "generation_summary.json").write_text(
        json.dumps(summary, indent=2), encoding="utf-8"
    )

    if summary["validation"]["failed"]:
        raise SystemExit("Generation completed with failed validation checks.")

    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
