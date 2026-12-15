# LeadMaxx outcome-informed skill

This evaluation used won/lost outcomes observed through 2026-12-15.
Scoring used 278 distinct pre-outcome lead snapshots. The candidate passed the evaluation gate and awaits a CRO decision.
Scoring candidate ID is `72d200aa-0b27-47ba-ba8e-4ab5decdc187`.
The temporal validation split contained 84 records.
Candidate average precision was 0.6198 and the rubric baseline was 0.5411.
Candidate Brier score was 0.2357 against 0.2491 for the constant-rate comparison.

The planner candidate passed the evaluation gate and awaits a CRO decision.
Planner candidate ID is `88797b4e-97ff-4f7a-8b88-425d98b6ae04`.
- linkedin_ads used 24 training and 24 held-out scored observations. Monthly holdout error was 371803.09 in the workspace currency.
- meta_ads used 30 training and 30 held-out scored observations. Monthly holdout error was 192375.89 in the workspace currency.
- website_forms used 24 training and 24 held-out scored observations. Monthly holdout error was 76751.92 in the workspace currency.

## How to apply these observations

- Use the currently active scoring and planner versions when interpreting reports.
- Treat forecast values as scenario estimates derived from acquisition cohorts and booked revenue.
- Use the score factors and missing inputs to explain qualification. Verify object access before retrieving details.
- Keep CRM actions attached to a qualified lead and a matching human approval.
- This record includes aggregate evaluation evidence. Synthetic outcomes do not establish production performance.
