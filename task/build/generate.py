#!/usr/bin/env python3
"""Generate the account archive, reported ledger, and independent target truth."""
from pathlib import Path
import io
import sys
import zipfile

import numpy as np
import pandas as pd

SEED = 904_117
N = 150_000
TRUTH_N = 5_000_000
CHANNELS = ("orbit", "pulse", "anchor")
SOURCE_STRATA = np.array([.25, .15, .14, .10, .12, .08, .08, .04, .025, .015])
TARGET_STRATA = np.array([.08, .08, .09, .09, .11, .12, .13, .12, .10, .08])


def sigmoid(x):
    return 1 / (1 + np.exp(-np.clip(x, -35, 35)))


def baseline(rng, n, probabilities=SOURCE_STRATA):
    stratum = rng.choice(10, n, p=probabilities)
    market = stratum // 2
    annual = stratum % 2
    health = rng.normal(.35 * (market - 2) - .25 * annual, .9, n)
    log_seats = np.clip(rng.normal(2.6 + .28 * market + .20 * annual, .65, n), .5, 5.7)
    enterprise = rng.binomial(1, sigmoid(-2.0 + .45 * log_seats + .22 * market), n)
    partner = rng.binomial(1, sigmoid(-.7 + .35 * annual - .18 * health), n)
    return stratum, market, annual, health, log_seats, enterprise, partner


def assignment_probabilities(x):
    _, market, annual, health, log_seats, enterprise, partner = x
    score = np.column_stack([
        -.35 * health + .15 * annual + .18 * enterprise,
        .70 * health + .28 * partner - .15 * annual,
        -.12 * health + .22 * log_seats - .20 * partner,
    ])
    score -= score.max(axis=1, keepdims=True)
    p = np.exp(score); p /= p.sum(axis=1, keepdims=True)
    return .40 * p + .60 / 3


def draw_actions(rng, probabilities):
    u = rng.random(len(probabilities))
    return (u[:, None] > np.cumsum(probabilities, axis=1)).sum(1)


def inclusion_probability(x):
    _, market, annual, health, log_seats, enterprise, partner = x
    return sigmoid(-2.55 + .16 * market + .22 * annual - .22 * health + .20 * enterprise)


def economics(x, action, month):
    _, market, annual, health, log_seats, enterprise, partner = x
    orbit, pulse, anchor = action == 0, action == 1, action == 2
    base = 28 + 7.5 * log_seats + 13 * enterprise + 3 * market + 5 * annual
    # Contract size and channel economics interact strongly with the cohort mix:
    # Pulse is lucrative in legacy small-market strata while Orbit scales with tier.
    multiplier = (.60 + .20 * market) * orbit + (1.85 - .20 * market) * pulse + .96 * anchor
    # Pulse front-loads billings but has substantially worse durable retention.
    gross = base * multiplier * (1 + .08 * np.exp(-(month - 1) / 4) * pulse)
    eta = -3.25 - .42 * health - .18 * annual - .13 * enterprise + .035 * month
    eta += -.32 * orbit + .52 * pulse - .18 * anchor
    eta += .20 * pulse * (month > 8) - .15 * orbit * annual
    hazard = sigmoid(eta)
    refund_fraction = sigmoid(-1.05 + .34 * (month < 5) + .40 * pulse + .18 * partner + .12 * health)
    return gross, hazard, refund_fraction


def reporting_probability(event_type, account_age, event_month, action, health):
    lag = account_age - event_month
    pulse = action == 1
    refund = event_type == "refund"
    eta = 1.45 + .18 * np.minimum(lag, 8) - .85 * refund - .42 * refund * pulse - .12 * health
    return sigmoid(eta)


def fixed_npz(path, arrays):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, array in arrays.items():
            payload = io.BytesIO(); np.lib.format.write_array(payload, np.asarray(array), allow_pickle=False)
            info = zipfile.ZipInfo(f"{name}.npy", (2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, payload.getvalue())


def build(data_dir):
    rng = np.random.default_rng(SEED)
    x = baseline(rng, N)
    stratum, market, annual, health, log_seats, enterprise, partner = x
    inclusion_p = inclusion_probability(x)
    calibration = rng.random(N) < inclusion_p
    observational_p = assignment_probabilities(x)
    assignment_p = np.where(calibration[:, None], 1 / 3, observational_p)
    action = draw_actions(rng, assignment_p)
    age = np.where(calibration, rng.integers(27, 34, N), rng.integers(3, 19, N))
    observed_months = np.where(calibration, 24, np.minimum(age, 24))
    target_weight = TARGET_STRATA[stratum] / SOURCE_STRATA[stratum]
    ids = np.arange(3_100_000, 3_100_000 + N)

    accounts = pd.DataFrame({
        "account_id": ids,
        "archive_cohort": rng.integers(0, 52, N),
        "mix_stratum": stratum,
        "market_tier": market,
        "annual_contract": annual,
        "health_score": np.round(health, 6),
        "log_seats": np.round(log_seats, 6),
        "enterprise": enterprise,
        "partner_referred": partner,
        "channel": np.asarray(CHANNELS)[action],
        "channel_assignment_probability": np.round(assignment_p[np.arange(N), action], 9),
        "calibration_holdout": calibration.astype(int),
        "calibration_inclusion_probability": np.round(inclusion_p, 9),
        "account_age_months": age,
        "observable_billing_months": observed_months,
        "target_mix_weight": np.round(target_weight, 9),
    })

    active = np.ones(N, dtype=bool)
    ledger_parts = []
    for month in range(1, 25):
        eligible = active & (observed_months >= month)
        gross_mean, hazard, refund_fraction = economics(x, action, month)
        # Realized positive charges retain ordinary account-level billing noise.
        charge = gross_mean * rng.lognormal(-.5 * .13 ** 2, .13, N)
        churn = active & (rng.random(N) < hazard)
        refund = churn * charge * refund_fraction * rng.uniform(.78, 1.22, N)
        for event_name, amount, event_mask in (
            ("charge", charge, eligible),
            ("refund", -refund, eligible & churn),
        ):
            candidates = np.flatnonzero(event_mask)
            if not len(candidates):
                continue
            types = np.repeat(event_name, len(candidates))
            probs = reporting_probability(types, age[candidates], month, action[candidates], health[candidates])
            keep = rng.random(len(candidates)) < probs
            j = candidates[keep]
            p = probs[keep]
            delay_scale = np.where(event_name == "refund", 18, 7)
            delays = np.minimum(120, rng.geometric(1 / delay_scale, len(j)))
            ledger_parts.append(pd.DataFrame({
                "event_id": [f"{event_name[0]}{month:02d}-{k}" for k in j],
                "account_id": ids[j],
                "billing_month": month,
                "event_type": event_name,
                "net_amount_usd": np.round(amount[j], 4),
                "reporting_delay_days": delays,
                "event_reporting_probability": np.round(p, 9),
            }))
        active &= ~churn

    ledger = pd.concat(ledger_parts, ignore_index=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    accounts.to_csv(data_dir / "accounts.csv.gz", index=False, float_format="%.9g",
                    compression={"method": "gzip", "compresslevel": 9, "mtime": 0})
    ledger.to_csv(data_dir / "billing_events.csv.gz", index=False, float_format="%.9g",
                  compression={"method": "gzip", "compresslevel": 9, "mtime": 0})
    pd.DataFrame({"channel": CHANNELS, "description": [
        "durable lifecycle onboarding", "front-loaded promotional acquisition", "contract-first acquisition"
    ]}).to_csv(data_dir / "channels.csv", index=False)
    pd.DataFrame({
        "mix_stratum": np.arange(10),
        "archive_share": SOURCE_STRATA,
        "target_share": TARGET_STRATA,
        "target_mix_weight": TARGET_STRATA / SOURCE_STRATA,
    }).to_csv(data_dir / "target_mix.csv", index=False, float_format="%.9g")
    return accounts, ledger


def build_truth(truth_dir):
    rng = np.random.default_rng(SEED + 73)
    sums = np.zeros(3); processed = 0
    while processed < TRUTH_N:
        n = min(250_000, TRUTH_N - processed)
        x = baseline(rng, n, TARGET_STRATA)
        for a in range(3):
            action = np.full(n, a)
            survival = np.ones(n)
            value = np.zeros(n)
            for month in range(1, 25):
                gross, hazard, refund_fraction = economics(x, action, month)
                value += survival * gross * (1 - hazard * refund_fraction)
                survival *= 1 - hazard
            sums[a] += value.sum()
        processed += n
    truth_dir.mkdir(parents=True, exist_ok=True)
    fixed_npz(truth_dir / "ltv_truth.npz", {
        "channel": np.asarray(CHANNELS), "value": sums / TRUTH_N, "population_size": TRUTH_N,
    })


def main():
    root = Path(__file__).parents[1]
    data = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "environment/data"
    truth = Path(sys.argv[2]) if len(sys.argv) > 2 else root / "tests/truth"
    accounts, ledger = build(data); build_truth(truth)
    print(accounts.groupby(["calibration_holdout", "channel"]).size())
    print(f"reported ledger events: {len(ledger)}")
    z = np.load(truth / "ltv_truth.npz")
    print(dict(zip(z["channel"], z["value"])))


if __name__ == "__main__":
    main()
