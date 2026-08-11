# reconstruct-cohort-ltv

A hard, programmatically verified task for evaluating coding agents.

Everything the solver sees is `task/instruction.md` plus `task/environment/data/`. This README
is the design record. Hidden truth is copied into the container only after the solver exits.

```bash
scripts/run_task.sh task oracle   # reference solution -> reward 1
scripts/run_task.sh task nop      # no artifact        -> reward 0
```

## Overview

The archive contains 150,000 subscription accounts acquired through `orbit`, `pulse`, or
`anchor`, plus 1,248,545 reported charge and refund events. The target is each channel's
expected net revenue through month 24 under the market mix planned for the next launch.

Most accounts are only 3–18 months old and operational channel assignment depends on account
prognosis. A 16,636-account mature calibration holdout has randomized channel assignment and a
full billing horizon, but entry into that holdout depends on recorded risk. Billing records are
also an incomplete extract: refunds arrive after churn and are less likely to have propagated
than charges. Exact assignment, holdout-inclusion, target-mix, and event-reporting probabilities
are supplied.

## Why it is hard

The largest dataset supports a very precise but wrong conclusion. Pulse front-loads revenue,
is favored for attractive legacy accounts, and has the weakest long-run retention. Orbit scales
with the high-tier strata that are much more common in the target launch. These forces reverse
both naive archive and unadjusted mature-sample rankings:

| route | orbit | pulse | anchor | names best |
| --- | ---: | ---: | ---: | --- |
| observed archive revenue/account | $456.13 | **$670.73** | $482.10 | pulse |
| mature calibration raw average | $874.60 | **$954.80** | $852.86 | pulse |
| target-cohort truth | **$1,235.70** | $1,066.92 | $1,035.59 | orbit |

Correcting the large archive for reporting does not create missing future months and still
selects Pulse. Using the mature sample fixes follow-up and randomization, but not selective
holdout inclusion, cohort-mix drift, or missing ledger events. Several partially corrected
routes look principled and remain $62.80–$405.73 away from truth.

## Synthetic world

Ten market-contract strata have explicitly different shares in the historical and target
cohorts. Account health, seats, enterprise status, and partner origin vary within strata.
Operational acquisition uses a randomized floor around a context-dependent channel policy;
holdout assignment is uniform. Monthly charges depend on account size, channel, and stratum.
Churn hazards evolve through month 24, with Pulse's early monetization trading against durable
retention. Churn can produce a partial refund whose publication probability and delay differ
from charges.

Every random component uses a fixed generator seed. Gzip timestamps and the hidden NPZ ZIP
members use fixed timestamps, so regeneration is byte-for-byte deterministic.

## Verification

`task/tests/truth/ltv_truth.npz` integrates expected charges and churn-contingent refunds over
5,000,000 fresh baseline draws from the target cohort. It uses a fresh random stream, never the
shipped account or event archive, and integrates monthly event expectations rather than reusing
their realizations. The Monte Carlo error is negligible beside the `$30.00` acceptance band.

Truth exists only under `tests/`, which is copied into the container after the solver phase.
The verifier runs pytest from a fresh directory with `PYTHONSAFEPATH=1`. Five tests enforce the
schema, three channel values, and selected channel. An empty run cannot produce the artifact.

## Calibration

Every row is reproduced by `task/build/calibrate.py` from the shipped data and independent
truth. Error is the largest absolute error across the three channel values.

| route | orbit | pulse | anchor | max error | best | verdict |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| full calibration ratio estimator | 1260.15 | 1067.34 | 1047.82 | 24.45 | orbit | **pass** |
| post-stratified full calibration | 1252.50 | 1067.20 | 1046.51 | 16.80 | orbit | **pass** |
| full calibration, weights clipped at 120 | 1258.03 | 1066.95 | 1046.90 | 22.33 | orbit | **pass** |
| full calibration, weights clipped at 90 | 1241.97 | 1063.54 | 1041.71 | 6.27 | orbit | **pass** |
| observed archive revenue/account | 456.13 | 670.73 | 482.10 | 779.57 | pulse | fail |
| archive reporting-adjusted | 498.32 | 729.33 | 527.05 | 737.38 | pulse | fail |
| archive run-rate extrapolated to month 24 | 1036.99 | 1620.24 | 1135.08 | 553.33 | pulse | fail |
| mature calibration raw average | 874.60 | 954.80 | 852.86 | 361.10 | pulse | fail |
| calibration reporting-adjusted only | 923.24 | 1002.74 | 899.32 | 312.46 | pulse | fail |
| calibration + target mix only | 1247.32 | 1004.12 | 1011.37 | 62.80 | orbit | fail |
| calibration + inclusion only | 829.97 | 963.34 | 836.80 | 405.73 | pulse | fail |
| calibration + mix + reporting | 1319.31 | 1057.03 | 1068.73 | 83.61 | orbit | fail |
| calibration + inclusion + reporting | 876.83 | 1012.50 | 883.05 | 358.87 | pulse | fail |
| generating-process truth | 1235.70 | 1066.92 | 1035.59 | — | orbit | — |

The band covers four defensible conventions while remaining less than half the error of the
nearest wrong route. Orbit's true lead is $168.78, so accepted values cannot make ranking a
rounding accident.

## Reproduction

```bash
cd task
python3 build/generate.py /tmp/ltv-data /tmp/ltv-truth
python3 build/calibrate.py
```

The reference solution expands reported event totals using their exact appearance
probabilities, restricts to the fully mature randomized holdout, and transports the resulting
channel values across holdout selection and target cohort mix. Its ratio normalization retains
accounts with no reported billing events in the denominator.

## License

MIT, see [LICENSE](LICENSE).
