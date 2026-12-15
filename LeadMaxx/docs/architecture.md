# LeadMaxx architecture

```mermaid
flowchart LR
    Browser[React dashboard] --> Edge[Nginx same-origin gateway]
    Client[Agent JSON or MCP client] --> Edge
    Edge --> Identity[Keycloak OAuth and OIDC]
    Edge --> API[FastAPI and official MCP SDK]
    API --> Services[Authorization and application services]
    Services --> DB[(PostgreSQL)]
    Worker[CRM job worker] --> DB
    Services --> LLM[Opt-in OpenAI adapter]
    Worker --> CRM[Opt-in HubSpot adapter]
```

LeadMaxx is a modular monolith. The FastAPI routes and MCP tools call shared application services. Ingestion normalizes files into a persisted preview and uses one workspace transaction to commit leads, campaigns, touchpoints and spend. Financial logic uses integer paise; calculated charts read the same report service across entry points.

Keycloak issues short-lived signed tokens. LeadMaxx resolves identities, role permissions and workspace or actor scope from stored principals. Machine tokens add scope requirements and MCP additionally requires the resource audience. PostgreSQL composite foreign keys prevent cross-workspace references. The migration, application, readiness and identity roles have separate credentials. The API, Keycloak administration interface and database have no published host ports.

Approval hashes bind CRM jobs to a lead, score and exact permitted payload. PostgreSQL stores job states and leases before the worker contacts HubSpot. Contact writes and deal outcomes reconcile using stable provider IDs. Hosted mode needs an HTTPS reverse proxy and durable PostgreSQL storage.

Scoring and budget recommendations are deterministic while a configured model interprets prompt intent only. Outcome learning retains baseline and candidate versions, validates using earlier training and later validation data, and requires a CRO decision before switching. The generated skill contains aggregate evidence and version references.
