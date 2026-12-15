"""Send one daily update for the configured local or hosted sales agent."""
import argparse
import json
import os
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

class RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


opener = build_opener(RejectRedirects())
parser = argparse.ArgumentParser()
parser.add_argument("date", help="Reporting date in ISO format")
parser.add_argument("status", choices=["on_track", "at_risk", "blocked"])
parser.add_argument("summary", help="Short self-reported update without contact details")
arguments = parser.parse_args()
origin = os.environ.get("APP_PUBLIC_URL", "http://localhost:3000").rstrip("/")
host = urlsplit(origin)
if host.scheme != "https" and host.hostname not in {"localhost", "127.0.0.1", "::1"}:
    raise SystemExit("Use HTTPS for external identity and sales endpoints.")
form = urlencode({
    "grant_type": "client_credentials", "client_id": "leadmaxx-sales",
    "client_secret": os.environ["DEMO_SALES_SECRET"],
}).encode()
auth_request = Request(
    f"{origin}/identity/realms/leadmaxx/protocol/openid-connect/token", data=form,
    headers={"Content-Type": "application/x-www-form-urlencoded"},
)
with opener.open(auth_request, timeout=10) as response:
    token = json.load(response)["access_token"]
update = Request(
    f"{origin}/agent/v1/sales/daily-update", data=json.dumps(vars(arguments)).encode(),
    headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
)
with opener.open(update, timeout=10) as response:
    print(json.dumps(json.load(response)))
