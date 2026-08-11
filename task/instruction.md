`/app/data` contains account and billing archives from three acquisition channels. Finance wants
the expected net revenue through month 24 for the target launch cohort if every account were
acquired through each channel.

- `accounts.csv.gz` has one row per archived account. `account_id` is its unique identifier and
  `archive_cohort` is its zero-indexed signup cohort. `mix_stratum` indexes the joint market and
  contract stratum. Baseline fields are `market_tier`, `annual_contract`, `health_score`,
  `log_seats`, `enterprise`, and `partner_referred`. `channel` is the assigned acquisition
  channel and `channel_assignment_probability` is its exact conditional assignment probability.
  For rows where `calibration_holdout` is 1, channel assignment was randomized and independent
  of all potential billing histories.
- `calibration_inclusion_probability` is the exact conditional probability that an account was
  selected for the mature calibration holdout; selection used only the recorded baseline fields.
  All holdout accounts were followed beyond month 24. `account_age_months` is age at archive
  extraction and `observable_billing_months` is the number of post-signup months eligible to
  appear in the archive. Non-holdout accounts have shorter, varying follow-up.
- `target_mix_weight` is the exact target-cohort share divided by archive-cohort share for the
  account's `mix_stratum`. `target_mix.csv` lists `mix_stratum`, `archive_share`, `target_share`,
  and that same `target_mix_weight` for every stratum.
- `billing_events.csv.gz` contains the reported ledger events. `event_id` is unique,
  `account_id` joins to the account file, and `billing_month` is the 1-indexed month after signup.
  `event_type` is either `charge` or `refund`; `net_amount_usd` is positive for a charge and
  negative for a refund. `reporting_delay_days` is the delay before that event reached this
  archive. `event_reporting_probability` is the event's exact probability of appearing in the
  extract. Conditional on the recorded account fields, channel, month, event type, and account
  age, reporting is independent across realized events and independent of event amount.
- Refunds occur only after churn and their reporting delays differ from charges. Every realized
  charge or refund in an account's observable billing window has positive reporting probability.
  Accounts with no reported events remain present in `accounts.csv.gz`.
- `channels.csv` contains `channel` and its plain-language `description` for every registered
  acquisition channel.

Report `/app/ltv_report.json` with each channel's target-cohort 24-month net LTV in US dollars
and the channel with the largest value.

```json
{
  "ltv_24m_usd": {
    "orbit": 0.0,
    "pulse": 0.0,
    "anchor": 0.0
  },
  "best_channel": "orbit"
}
```

Each LTV must be a finite JSON number greater than zero and within `$30.00` absolute error of
its true value. `best_channel` must match exactly.
