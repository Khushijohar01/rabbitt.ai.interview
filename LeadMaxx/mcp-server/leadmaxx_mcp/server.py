from collections.abc import Callable
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import AnyHttpUrl, Field

Handler = Callable[..., dict]
Model = Literal["first_touch", "last_touch", "multi_touch"]
Breakdown = Literal["channel", "campaign", "industry"]
Limit = Annotated[int, Field(ge=1, le=100)]
Offset = Annotated[int, Field(ge=0, le=10_000)]


def build_mcp(issuer: str, resource: str, verifier: TokenVerifier, handler: Handler) -> FastMCP:
    origin = urlsplit(resource)
    server = FastMCP(
        name="LeadMaxx",
        instructions="Revenue data is scoped to the authenticated workspace. CRM pushes require human approval.",
        token_verifier=verifier,
        auth=AuthSettings(
            issuer_url=AnyHttpUrl(issuer), resource_server_url=AnyHttpUrl(resource),
            required_scopes=["leadmaxx"], validate_token_resource=True,
        ),
        transport_security=TransportSecuritySettings(
            allowed_hosts=[origin.netloc], allowed_origins=[f"{origin.scheme}://{origin.netloc}"],
        ),
        json_response=True, stateless_http=True, max_request_body_size=256 * 1024,
        log_level="WARNING",
    )
    read_only = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True)

    def invoke(tool: str, **arguments) -> dict[str, Any]:
        access: AccessToken | None = get_access_token()
        if access is None:
            raise ValueError("Bearer authorization required")
        return handler(tool, access.token, **arguments)

    @server.tool(annotations=read_only, structured_output=True)
    def get_leads(good_only: bool = False, limit: Limit = 25, offset: Offset = 0) -> dict[str, Any]:
        """List scoped and redacted LeadMaxx leads."""
        return invoke("get_leads", good_only=good_only, limit=limit, offset=offset)

    @server.tool(annotations=read_only, structured_output=True)
    def get_lead_score(lead_id: str) -> dict[str, Any]:
        """Read a scoped lead's score and contributing factors."""
        return invoke("get_lead_score", lead_id=lead_id)

    @server.tool(annotations=read_only, structured_output=True)
    def attribution_report(
        date_from: str | None = None, date_to: str | None = None,
        model: Model = "first_touch", breakdown: Breakdown = "channel", channel: str | None = None,
        campaign_id: str | None = None, industry: str | None = None,
    ) -> dict[str, Any]:
        """Return spend, pipeline and booked revenue attributed across groups."""
        return invoke(
            "attribution_report", date_from=date_from, date_to=date_to, model=model,
            breakdown=breakdown, channel=channel, campaign_id=campaign_id, industry=industry,
        )

    @server.tool(annotations=read_only, structured_output=True)
    def get_insights(date_from: str | None = None, date_to: str | None = None) -> dict[str, Any]:
        """Return estimated financial exposures ranked by impact."""
        return invoke("get_insights", date_from=date_from, date_to=date_to)

    @server.tool(annotations=read_only, structured_output=True)
    def what_if(channel: str, additional_budget: str, currency: str, as_of: str | None = None) -> dict[str, Any]:
        """Estimate a channel budget change using mature acquisition cohorts."""
        return invoke("what_if", channel=channel, additional_budget=additional_budget, currency=currency, as_of=as_of)

    @server.tool(structured_output=True, annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=True))
    def push_to_crm(lead_id: str, approval_id: str, idempotency_key: str) -> dict[str, Any]:
        """Queue an approved, idempotent HubSpot contact upsert."""
        return invoke("push_to_crm", lead_id=lead_id, approval_id=approval_id, idempotency_key=idempotency_key)

    @server.tool(annotations=read_only, structured_output=True)
    def get_sales_performance(
        date_from: str | None = None, date_to: str | None = None, actor_id: str | None = None,
    ) -> dict[str, Any]:
        """Read permitted sales meeting, pipeline and cost metrics."""
        return invoke("get_sales_performance", date_from=date_from, date_to=date_to, actor_id=actor_id)

    @server.tool(structured_output=True, annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True))
    def report_daily_update(date: str, status: Literal["on_track", "at_risk", "blocked"], summary: str) -> dict[str, Any]:
        """Record the authenticated sales agent's own daily update."""
        return invoke("report_daily_update", date=date, status=status, summary=summary)

    return server
