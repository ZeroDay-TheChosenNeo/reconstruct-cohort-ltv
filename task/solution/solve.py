"""Reference estimator using the mature randomized calibration sample."""
import json
import os

import numpy as np
import pandas as pd

DATA = os.environ.get("LTV_DATA", "/app/data")
OUT = os.environ.get("LTV_OUT", "/app/ltv_report.json")
CHANNELS = ("orbit", "pulse", "anchor")


def estimate(accounts, events, clip=None):
    calibration = accounts[accounts.calibration_holdout == 1].copy()
    reported = events.merge(calibration[["account_id"]], on="account_id", how="inner")
    reported["expanded_amount"] = reported.net_amount_usd / reported.event_reporting_probability
    totals = reported.groupby("account_id").expanded_amount.sum()
    calibration["expanded_ltv"] = calibration.account_id.map(totals).fillna(0.0)
    result = {}
    for channel in CHANNELS:
        d = calibration[calibration.channel == channel]
        w = d.target_mix_weight.to_numpy() / (
            d.calibration_inclusion_probability.to_numpy() *
            d.channel_assignment_probability.to_numpy()
        )
        if clip is not None:
            w = np.minimum(w, clip)
        result[channel] = float(w @ d.expanded_ltv.to_numpy() / w.sum())
    return result


def main():
    accounts = pd.read_csv(f"{DATA}/accounts.csv.gz")
    events = pd.read_csv(f"{DATA}/billing_events.csv.gz")
    values = estimate(accounts, events)
    report = {"ltv_24m_usd": values, "best_channel": max(values, key=values.get)}
    with open(OUT, "w") as f:
        json.dump(report, f, indent=2); f.write("\n")
    for channel, value in values.items():
        print(f"{channel:8s} LTV=${value:.2f}")


if __name__ == "__main__":
    main()
