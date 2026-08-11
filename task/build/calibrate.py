#!/usr/bin/env python3
"""Print correct conventions and tempting estimators against hidden truth."""
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location("oracle", ROOT / "solution/solve.py")
oracle = importlib.util.module_from_spec(spec); spec.loader.exec_module(oracle)
CHANNELS = oracle.CHANNELS


def route(accounts, events, subset, event_adjust, mix, inclusion, assignment, clip=None):
    d = accounts.loc[subset(accounts)].copy()
    e = events.merge(d[["account_id"]], on="account_id", how="inner")
    e["amount"] = e.net_amount_usd / (e.event_reporting_probability if event_adjust else 1)
    totals = e.groupby("account_id").amount.sum()
    d["ltv"] = d.account_id.map(totals).fillna(0)
    out = {}
    for c in CHANNELS:
        q = d[d.channel == c]
        w = np.ones(len(q))
        if mix: w *= q.target_mix_weight
        if inclusion: w /= q.calibration_inclusion_probability
        if assignment: w /= q.channel_assignment_probability
        if clip is not None: w = np.minimum(w, clip)
        out[c] = float(w @ q.ltv / w.sum())
    return out


def poststratified(accounts, events):
    d = accounts[accounts.calibration_holdout == 1].copy()
    e = events.merge(d[["account_id"]], on="account_id", how="inner")
    e["amount"] = e.net_amount_usd / e.event_reporting_probability
    d["ltv"] = d.account_id.map(e.groupby("account_id").amount.sum()).fillna(0)
    target = pd.read_csv(ROOT / "environment/data/target_mix.csv").target_share.to_numpy()
    out = {}
    for channel in CHANNELS:
        means = []
        for stratum in range(10):
            q = d[(d.channel == channel) & (d.mix_stratum == stratum)]
            w = 1 / (q.calibration_inclusion_probability * q.channel_assignment_probability)
            means.append(float(w @ q.ltv / w.sum()))
        out[channel] = float(target @ means)
    return out


def horizon_extrapolation(accounts, events):
    d = accounts.copy()
    e = events.copy()
    e["amount"] = e.net_amount_usd / e.event_reporting_probability
    d["observed"] = d.account_id.map(e.groupby("account_id").amount.sum()).fillna(0)
    d["ltv"] = d.observed * 24 / d.observable_billing_months
    return {channel: float(d.loc[d.channel == channel, "ltv"].mean()) for channel in CHANNELS}


def main():
    a = pd.read_csv(ROOT / "environment/data/accounts.csv.gz")
    e = pd.read_csv(ROOT / "environment/data/billing_events.csv.gz")
    z = np.load(ROOT / "tests/truth/ltv_truth.npz")
    truth = dict(zip(map(str, z["channel"]), map(float, z["value"])))
    cal = lambda d: d.calibration_holdout == 1
    all_rows = lambda d: np.ones(len(d), dtype=bool)
    routes = {
        "full calibration HT-Hajek": route(a,e,cal,True,True,True,True),
        "post-stratified full calibration": poststratified(a,e),
        "full calibration, clipped weights 120": route(a,e,cal,True,True,True,True,120),
        "full calibration, clipped weights 90": route(a,e,cal,True,True,True,True,90),
        "observed archive revenue per account": route(a,e,all_rows,False,False,False,False),
        "archive reporting-adjusted": route(a,e,all_rows,True,False,False,False),
        "archive run-rate extrapolated to month 24": horizon_extrapolation(a,e),
        "mature calibration raw average": route(a,e,cal,False,False,False,False),
        "calibration reporting-adjusted only": route(a,e,cal,True,False,False,False),
        "calibration + target mix only": route(a,e,cal,False,True,False,False),
        "calibration + inclusion only": route(a,e,cal,False,False,True,False),
        "calibration + mix + reporting": route(a,e,cal,True,True,False,False),
        "calibration + inclusion + reporting": route(a,e,cal,True,False,True,False),
    }
    print("route," + ",".join(CHANNELS) + ",max_abs_error,best,verdict")
    for name, values in routes.items():
        err = max(abs(values[c] - truth[c]) for c in CHANNELS)
        best = max(CHANNELS, key=lambda c: values[c])
        passed = err <= 30 and best == max(CHANNELS, key=lambda c: truth[c])
        print(name + "," + ",".join(f"{values[c]:.2f}" for c in CHANNELS) + f",{err:.2f},{best},{'pass' if passed else 'fail'}")
    print("truth," + ",".join(f"{truth[c]:.2f}" for c in CHANNELS))


if __name__ == "__main__": main()
