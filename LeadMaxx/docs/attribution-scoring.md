# Attribution and financial calculations

Spend is stored in integer paise. Network responses use decimal strings with an explicit reporting currency. The default report covers the latest 180 reporting days. Date ranges are half-open and the observation cutoff uses the workspace timezone.

For each deal, select distinct touches in the 180 days ending at the close for a won deal or at the report cutoff for open pipeline. Sort by occurrence and stable ID. First touch assigns all credit to the earliest event, last touch to the latest, and linear multi-touch divides credit among all eligible events. Allocate any remaining paise in chronological order. Deals with no eligible touch retain their full amount in the unattributed bucket.

For INR 600,000 and three eligible Google, LinkedIn and offline touches in that order, first touch credits Google INR 600,000, last touch credits offline INR 600,000, and linear credits INR 200,000 to each. Spend uses its transaction date, booked revenue uses the deal close, and pipeline uses the latest stage event as of the cutoff. Industry spend requires a campaign industry tag. Channel and campaign filters select shares after allocation, so filtered subtotals reconcile with the unfiltered report.

Revenue recovery groups attributed booked revenue by the month and campaign of the credited touch. The first month with cumulative booked revenue at or above original spend gives the recovery month. The chart reports booked revenue recovery. For insights, rank channels by remaining spend after attributed booked revenue in cohorts with at least three months of observations.

## Qualification scoring

The initial version assigns 25 points for industry fit, 20 for job role, 25 for engagement, 10 for acquisition source and 20 for intent. The role rubric recognizes decision-making titles and caps the effect of engagement. Missing fields receive conservative points and are listed in the score response. A lead qualifies at 75 out of 100. For example, contributions of 25, 15, 20, 8 and 15 yield 83. Each stored score records its feature values, version, reason codes and timestamp.

Scenario seed data includes initial acquisition-time snapshots derived from the known synthetic fixture contacts and their eligible initial touches. New imports score at ingestion time. Prospective analytics count qualified leads from snapshots observed by the report cutoff.

## Forecast and allocation

The forecast uses acquisition cohorts observed at least 90 days before the requested observation date. It normalizes the preceding 180 days of cohort spend and acquisition to a 30-day baseline. Qualification uses an initial score within 14 days and before a won close. The forecast uses the first won deal per qualified lead. A source with insufficient or sparse support reports an explicit insufficient-data state.

At INR 100,000 baseline spend, 100 baseline leads and a response exponent of 0.5, another INR 300,000 yields 100 expected incremental leads. With qualification of 0.4 and conversion of 0.25, this yields 40 qualified leads and 10 expected deals. At INR 50,000 per won deal, expected incremental booked revenue is INR 500,000. The default exponent is an assumption of 0.65. Scenario bounds vary the exponent and conservative conversion factor. Recovery compares expected booked revenue over observed time-to-win against added spend.

Quarter allocation divides each channel’s incremental allocation across three equal months. It assigns budget increments by marginal booked revenue per unit, applies provided limits and returns the final paise exactly. This produces a deterministic recommendation with cohort evidence and uncertainty.

## Outcome evaluation and version changes

Training takes the first closed outcome per lead and its earliest score from before closure. It drops post-outcome features, uses distinct leads in a chronological 70/30 split, and requires at least 50 outcomes and enough wins and losses on both sides. A logistic candidate must stay within 0.02 average precision of the reference rubric and improve validation Brier score over a constant probability fitted on training data. The candidate qualification threshold is selected on training data.

The planner estimates monthly spend and qualified outcomes with a mature training window. A later acquisition cohort is held out, with its own maturation period. Eligible channels must have enough scored acquisitions and wins in both windows and absolute error within 10 percent of the persistence comparison. Versioned, approved inputs feed future planner results. Channels without validated replacements continue to use the ordinary mature cohort baseline.

An authorized CRO must explicitly promote a passing candidate. Promotion marks the former version retired and updates active scoring; rollback restores a retired version. Each run stores aggregate evidence and the generated skill hash. Retrieve the current evaluation artifact from the authenticated API, or export it from the local synthetic stack.

```sh
docker compose exec -T api python -m app.learning export --workspace 2abaee19-9022-4a81-9324-000000000001 > docs/skill.md
```
