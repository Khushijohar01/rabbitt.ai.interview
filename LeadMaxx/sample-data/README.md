# Synthetic connector files

The five connector types accept these UTF-8 CSV exports and compatible XLSX sheets. All names are fictional fixture labels and the contacts use reserved .example domains. Select the matching connector before previewing a file.

| Connector | Lead or attendee file | Spend file |
| --- | --- | --- |
| Meta Ads | `meta_ads.csv` | `meta_ads_spend.csv` |
| Google Ads | `google_ads.csv` | `google_ads_spend.csv` |
| LinkedIn Ads | `linkedin_ads.csv` | `linkedin_ads_spend.csv` |
| Website forms | `website_leads.csv` | `website_forms_spend.csv` |
| Offline events | `offline_events.csv` | `offline_spend.xlsx` |

`leads.xlsx` contains the same website leads as `website_leads.csv`. Upload either one, or use both to observe replay deduplication. The data covers January–November 2026, has cross-channel overlap and occasional missing fields.

Lead headers require `full_name,occurred_at,event_type` plus at least one populated stable source lead ID, email or phone per row. Spend files require `external_campaign_id,date,spend,currency`. Use ISO timestamps and the workspace currency. See the example files for optional headers. Timestamps without an offset use the workspace timezone. Use `leads` or `attendees` sheets for lead-shaped data and `spend` or `offline_spend` for spend-shaped data.
