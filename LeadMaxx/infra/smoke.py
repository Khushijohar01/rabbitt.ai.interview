import argparse
import json
from urllib.error import HTTPError
from urllib.request import urlopen


def request(base_url: str, path: str) -> tuple[int, dict[str, str], bytes]:
    try:
        response = urlopen(base_url + path, timeout=6)
    except HTTPError as error:
        response = error
    with response:
        headers = {name.lower(): value for name, value in response.headers.items()}
        return response.code, headers, response.read()


def check_health(base_url: str, path: str, status: int, body: str) -> None:
    code, headers, content = request(base_url, path)
    assert code == status, (path, status, code)
    assert headers["cache-control"] == "no-store", path
    assert json.loads(content) == {"status": body}, path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:3000")
    parser.add_argument("--database-down", action="store_true")
    parser.add_argument("--chatgpt-embed", action="store_true", help="Expect the opt-in ChatGPT preview framing policy")
    args = parser.parse_args()
    base_url = args.base_url.rstrip("/")

    code, headers, content = request(base_url, "/")
    assert code == 200 and b"<title>LeadMaxx</title>" in content
    policies = [directive.split() for directive in headers["content-security-policy"].split(";")]
    frame_ancestors = [policy for policy in policies if policy and policy[0] == "frame-ancestors"]
    if args.chatgpt_embed:
        assert frame_ancestors == [["frame-ancestors", "https://chatgpt.com"]]
        assert "x-frame-options" not in headers
    else:
        assert frame_ancestors == [["frame-ancestors", "'none'"]]
        assert headers["x-frame-options"] == "DENY"
    assert headers["x-content-type-options"] == "nosniff"
    check_health(base_url, "/health/live", 200, "ok")
    if args.database_down:
        check_health(base_url, "/health/ready", 503, "unavailable")
    else:
        check_health(base_url, "/health/ready", 200, "ok")

    for path in ("/docs", "/openapi.json"):
        assert request(base_url, path)[0] == 404, path

    code, headers, _ = request(base_url, "/api/v1/leads")
    assert code == 401 and headers["www-authenticate"] == "Bearer"

    for path in ("/agent/v1/leads", "/mcp"):
        code, headers, _ = request(base_url, path)
        assert code == 401 and headers["www-authenticate"].lower().startswith("bearer")

    state = "down" if args.database_down else "ready"
    print(f"Compose HTTP checks passed with database {state}.")


if __name__ == "__main__":
    main()
