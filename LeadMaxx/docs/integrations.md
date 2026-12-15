# Live integration configuration

The default Compose environment has both providers disabled. Tests substitute realistic HTTP responses inside the test process and do not send credentials or requests to external providers. A local synthetic lead, deal or agent update is labeled sample data.

## Prompt provider

Set `LLM_MODE=live`, `LLM_API_KEY` to an OpenAI project key with access to Chat Completions, and `LLM_MODEL` to a model supporting strict JSON Schema output. The default model setting is `gpt-4.1-mini`. Use a scoped project and a budget appropriate for the assessment. The API sends the redacted question, workspace date and currency to the fixed OpenAI HTTPS endpoint. It keeps authorization and reporting data retrieval local.

After approval to use the configured service, restart the API, sign in as CRO, and submit one report question. Compare its numeric values with the matching report and verify the provider's usage log. Then verify that disallowed requests still receive no write capability and that the app displays throttling or provider failures safely.

## HubSpot

1. Prepare a HubSpot sandbox or dedicated free test account. Set its reporting currency to the LeadMaxx workspace currency, INR in the fixture.
2. Create an authorized private app with contacts read/write and deals read access. Allow reading deal pipeline metadata. The adapter performs no provider configuration writes.
3. In the sandbox, provision contact properties `leadmaxx_key` (unique string), `leadmaxx_score` (number), and `leadmaxx_score_reasons` (text). The key anchors replay-safe upserts. Existing email matches are updated by actual contact ID and retain unrelated fields.
4. Set `HUBSPOT_MODE=live`, `HUBSPOT_ACCESS_TOKEN` to the sandbox private-app token and `HUBSPOT_CURRENCY` to that account's configured reporting currency. Start the worker with `docker compose --profile crm up -d`. It claims durable work from PostgreSQL with bounded retries and leases.
5. Select a synthetic qualified lead as CRO, approve its push and queue the job. Verify the provider contact and score/reasons against the job's contact ID. Repeat the same idempotency key and confirm one contact.
6. In the sandbox, associate a deal with that contact and move it to a won or lost stage. Queue “outcome sync” and verify the stage and amount in LeadMaxx. Check that repeating the sync preserves one deal and appends no duplicate event. Inspect skipped or unmapped counters before continuing pages using the prior job's `next_cursor`.
7. Revoke or rotate the sandbox key after evaluation. Preserve the durable database and keep secrets in environment settings or a secret manager throughout.

The mock HubSpot integration test runs with the local Compose stack and uses a separate synthetic workspace.

```sh
docker compose exec -T api python - < infra/crm_test.py
```

HubSpot API reference and private app setup. [HubSpot developer docs](https://developers.hubspot.com/docs/)
