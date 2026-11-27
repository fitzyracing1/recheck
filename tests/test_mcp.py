import io
import json

import httpx
import respx

from recheck.mcp_server import handle_request, serve


def test_initialize_and_list_tools():
    init = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "t"}},
        }
    )
    assert init["result"]["serverInfo"]["name"] == "recheck"
    assert "tools" in init["result"]["capabilities"]

    listed = handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    names = [t["name"] for t in listed["result"]["tools"]]
    assert names == ["recheck_sources"]
    schema = listed["result"]["tools"][0]["inputSchema"]
    assert "sources" in schema["properties"]


def test_notification_has_no_response():
    assert handle_request({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


@respx.mock
def test_tools_call_rechecks_sources():
    respx.get("https://example.com/page").mock(
        return_value=httpx.Response(200, text="<p>VideoOpenWeight</p>")
    )
    response = handle_request(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "recheck_sources",
                "arguments": {
                    "sources": [
                        {
                            "url": "https://example.com/page",
                            "quotes": ["VideoOpenWeight", "missing-claim-xyz"],
                        }
                    ]
                },
            },
        }
    )
    assert response["result"]["isError"] is False
    payload = json.loads(response["result"]["content"][0]["text"])
    assert payload["sources"][0]["status"] == "ok"
    assert payload["sources"][0]["quotes"][0]["found"] is True
    assert payload["sources"][0]["quotes"][1]["found"] is False


def test_stdio_framing_roundtrip():
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "t"}},
    }
    body = json.dumps(request).encode("utf-8")
    stdin = io.BytesIO(f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body)
    stdout = io.BytesIO()
    serve(stdin, stdout)
    raw = stdout.getvalue()
    assert raw.startswith(b"Content-Length:")
    header, _, rest = raw.partition(b"\r\n\r\n")
    length = int(header.split(b":")[1].strip())
    message = json.loads(rest[:length].decode("utf-8"))
    assert message["result"]["serverInfo"]["name"] == "recheck"
