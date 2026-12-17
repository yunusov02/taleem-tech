"""Other programs that read Tizm in somebody's name: how they get in and what they get."""

import base64
import hashlib
import ipaddress
import json
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from sqlmodel import select

from apps import outside
from apps.assistant import clients
from apps.assistant.models import AssistantCall, AssistantConnection
from apps.assistant.registry import TOOLS
from apps.errors import ApiError
from apps.types import RoleCode
from tests.conftest import TODAY

ROOT = "http://localhost"
SITE = "https://tizm.qtest.uz"
RESOURCE = f"{SITE}/mcp"
BACK = "http://localhost:43121/callback"
DOCUMENT = "https://claude.example/oauth/about.json"
VERIFIER = "a-secret-that-the-program-has-made-up-for-this-request"
CHALLENGE = (
    base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest())
    .rstrip(b"=")
    .decode()
)
MODERN = "2026-07-28"
META = "io.modelcontextprotocol/"


class Program:
    """What Claude or Cursor does on the other side."""

    def __init__(self, http: httpx.AsyncClient, client_id: str = ""):
        self.http, self.client_id = http, client_id
        self.access = self.refresh = ""

    async def register(self, name="Claude", uris=(BACK,)) -> httpx.Response:
        body = {"client_name": name, "redirect_uris": list(uris)}
        response = await self.http.post(f"{ROOT}/oauth/register", json=body)
        if response.status_code == 201:
            self.client_id = response.json()["client_id"]
        return response

    def asks(self, **other) -> dict:
        """What it puts into the address of /connect."""
        return {
            "client_id": self.client_id,
            "redirect_uri": BACK,
            "code_challenge": CHALLENGE,
            "code_challenge_method": "S256",
            "response_type": "code",
            "state": "its-own-mark",
            "resource": RESOURCE,
            **other,
        }

    async def take(self, **form) -> httpx.Response:
        response = await self.http.post(
            f"{ROOT}/oauth/token", data={"client_id": self.client_id, **form}
        )
        if response.status_code == 200:
            self.access = response.json()["access_token"]
            self.refresh = response.json()["refresh_token"]
        return response

    async def exchange(self, code: str, **other) -> httpx.Response:
        form = {
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": VERIFIER,
            "redirect_uri": BACK,
            "resource": RESOURCE,
        }
        return await self.take(**{**form, **other})

    async def renew(self, token: str | None = None) -> httpx.Response:
        token = self.refresh if token is None else token
        return await self.take(grant_type="refresh_token", refresh_token=token)

    async def send(self, body, headers=None, token=None) -> httpx.Response:
        token = self.access if token is None else token
        return await self.http.post(
            f"{ROOT}/mcp",
            content=body if isinstance(body, bytes) else json.dumps(body),
            headers={"Authorization": f"Bearer {token}", **(headers or {})},
        )

    async def ask(self, method, params=None, **options) -> httpx.Response:
        """The newer protocol: every request says everything about itself."""
        meta = {
            f"{META}protocolVersion": MODERN,
            f"{META}clientInfo": {"name": "Test", "version": "1"},
            f"{META}clientCapabilities": {},
        }
        params = {**(params or {}), "_meta": options.pop("meta", meta)}
        headers = {"MCP-Protocol-Version": MODERN, "Mcp-Method": method}
        if "name" in params:
            headers["Mcp-Name"] = params["name"]
        headers |= options.pop("headers", {})
        body = {"jsonrpc": "2.0", "id": 7, "method": method, "params": params}
        return await self.send(body, headers, **options)

    async def use(self, tool, **arguments) -> tuple[dict | str, bool]:
        response = await self.ask("tools/call", {"name": tool, "arguments": arguments})
        assert response.status_code == 200, response.text
        result = response.json()["result"]
        text = result["content"][0]["text"]
        return (text if result["isError"] else json.loads(text)), result["isError"]


@pytest.fixture
async def program(anonymous):
    one = Program(anonymous)
    assert (await one.register()).status_code == 201
    return one


async def switch_on(ceo) -> None:
    response = await ceo.patch("/centre/settings", json={"uses_assistant": True})
    assert response.status_code == 200, response.text


async def allow(person, program, **other) -> dict[str, str]:
    """The person presses the button. What the program finds in its address."""
    body = {**program.asks(**other), "is_allowed": True}
    response = await person.post("/assistant/connections", json=body)
    assert response.status_code == 200, response.text
    query = parse_qs(urlsplit(response.json()["address"]).query)
    return {key: value[0] for key, value in query.items()}


@pytest.fixture
async def connected(ceo, program):
    await switch_on(ceo)
    came_back = await allow(ceo, program)
    assert (await program.exchange(came_back["code"])).status_code == 200
    return program


# --- getting in -----------------------------------------------------------


async def test_a_program_learns_where_to_go(program):
    """It knows nothing but the address of /mcp."""
    for token in ("", "nonsense"):
        answer = await program.ask("tools/list", token=token)
        assert answer.status_code == 401
        challenge = answer.headers["WWW-Authenticate"]
        assert f'"{SITE}/.well-known/oauth-protected-resource/mcp"' in challenge

    about = await program.http.get(f"{ROOT}/.well-known/oauth-protected-resource/mcp")
    assert about.json()["resource"] == RESOURCE
    assert about.json()["authorization_servers"] == [SITE]
    server = await program.http.get(f"{ROOT}/.well-known/oauth-authorization-server")
    server = server.json()
    assert server["issuer"] == SITE
    assert server["authorization_endpoint"] == f"{SITE}/connect"
    assert server["code_challenge_methods_supported"] == ["S256"]


async def test_the_person_sees_who_is_asking(ceo, program):
    await switch_on(ceo)
    answer = await ceo.post("/assistant/connections/check", json=program.asks())
    assert answer.json() == {
        "name": "Claude",
        "site": "localhost",
        "is_proven": False,  # it has only told us so
        "sends_to": "localhost",
    }


async def test_allowed(ceo, program):
    await switch_on(ceo)
    came_back = await allow(ceo, program)
    assert came_back["state"] == "its-own-mark"
    assert came_back["iss"] == SITE
    tokens = await program.exchange(came_back["code"])
    assert tokens.json()["token_type"] == "Bearer"
    assert tokens.headers["Cache-Control"] == "no-store"

    told, is_error = await program.use("today")
    assert not is_error
    assert told["today"] == str(TODAY)
    assert told["page"] == f"{SITE}/today"


async def test_not_allowed(ceo, program):
    await switch_on(ceo)
    body = {**program.asks(), "is_allowed": False}
    answer = await ceo.post("/assistant/connections", json=body)
    query = parse_qs(urlsplit(answer.json()["address"]).query)
    assert query["error"] == ["access_denied"]
    assert "code" not in query


async def test_nobody_is_sent_to_a_strange_address(ceo, program):
    await switch_on(ceo)
    for other, code in (
        ({"redirect_uri": "https://thief.example/"}, "program_wrong"),
        ({"redirect_uri": "javascript:alert(1)"}, "program_wrong"),
        ({"resource": "https://other.example/mcp"}, "program_wrong"),
        ({"client_id": "nonsense"}, "program_unknown"),
        ({"code_challenge_method": "plain"}, "invalid_input"),
    ):
        for path in ("/assistant/connections/check", "/assistant/connections"):
            body = program.asks(**other)
            if not path.endswith("check"):
                body["is_allowed"] = True
            answer = await ceo.post(path, json=body)
            assert answer.json()["code"] == code, (other, path)


async def test_any_port_of_the_same_computer(ceo, program):
    """A program on a computer does not know beforehand which port is free."""
    await switch_on(ceo)
    for address, expected in (
        ("http://localhost:999/callback", 200),
        ("http://localhost:999/other", 400),
        ("http://127.0.0.1:999/callback", 400),
    ):
        body = program.asks(redirect_uri=address)
        answer = await ceo.post("/assistant/connections/check", json=body)
        assert answer.status_code == expected, address


async def test_addresses_a_program_may_register(program):
    for address, expected in (
        ("https://claude.ai/api/mcp/auth_callback", 201),
        ("cursor://anysphere.cursor-mcp/oauth/callback", 201),
        ("http://127.0.0.1/callback", 201),
        ("http://claude.ai/callback", 400),
        ("javascript://localhost/%0aalert(1)", 400),
        ("data:text/html,hello", 400),
        ("https://person@claude.ai/", 400),
        ("https://claude.ai/#part", 400),
    ):
        answer = await program.register(uris=[address])
        assert answer.status_code == expected, address
    for name in ("", "‮", "x" * 101):
        assert (await program.register(name=name)).status_code == 400


async def test_a_code_works_once_and_not_for_others(ceo, program):
    await switch_on(ceo)
    code = (await allow(ceo, program))["code"]
    assert (await program.exchange(code)).status_code == 200
    again = await program.exchange(code)
    assert (again.status_code, again.json()["error"]) == (400, "invalid_grant")

    for wrong in (
        {"code_verifier": "somebody has overheard the code"},
        {"client_id": "another"},
        {"redirect_uri": "http://localhost:1/callback"},
        {"code": "made-up"},
        {"grant_type": "password"},
    ):
        code = (await allow(ceo, program))["code"]
        answer = await program.exchange(**{"code": code, **wrong})
        assert answer.status_code == 400, wrong


async def test_renewal(connected, travel):
    first = connected.refresh
    travel(TODAY + timedelta(days=1))
    assert (await connected.renew()).status_code == 200
    second = connected.refresh
    assert second != first
    # The answer got lost: the program asks once more with the same token.
    assert (await connected.renew(first)).status_code == 200
    assert (await connected.use("today"))[1] is False


async def test_a_stolen_token_ends_the_connection(connected, travel):
    first = connected.refresh
    travel(TODAY + timedelta(days=1))
    assert (await connected.renew()).status_code == 200
    travel(TODAY + timedelta(days=2))
    assert (await connected.renew(first)).status_code == 400
    assert (await connected.renew()).status_code == 400
    assert (await connected.ask("tools/list")).status_code == 401


async def test_a_silent_program_is_forgotten(connected, travel):
    travel(TODAY + timedelta(days=61))
    assert (await connected.renew()).status_code == 400


async def test_a_program_can_leave(connected):
    answer = await connected.http.post(
        f"{ROOT}/oauth/revoke", data={"token": connected.refresh}
    )
    assert answer.status_code == 200
    assert (await connected.ask("tools/list")).status_code == 401


async def test_the_person_ends_it(ceo, connected):
    rows = (await ceo.get("/assistant/connections")).json()
    mine = next(row for row in rows if row["site"] == "localhost")
    assert mine["name"] == "Claude"
    answer = await ceo.delete(f"/assistant/connections/{mine['id']}")
    assert answer.status_code == 204
    assert (await connected.ask("tools/list")).status_code == 401
    assert (await connected.renew()).status_code == 400


async def test_whose_connections_are_seen(own, ceo, log_in, connected):
    """Whoever answers for the settings sees those of everybody."""
    assert len((await ceo.get("/assistant/connections")).json()) == 2
    manager = await log_in(own, RoleCode.MANAGER)
    rows = (await manager.get("/assistant/connections")).json()
    assert [row["id"] for row in rows] == [own.ids["connection_id"]]
    foreign = [row["id"] for row in (await ceo.get("/assistant/connections")).json()]
    foreign.remove(own.ids["connection_id"])
    answer = await manager.delete(f"/assistant/connections/{foreign[0]}")
    assert answer.status_code == 404


async def test_a_new_password_throws_programs_out(ceo, connected, travel):
    travel(TODAY + timedelta(days=1))
    body = {"current": "password", "new": "another-password"}
    answer = await ceo.put("/auth/password", json=body)
    assert answer.status_code < 300, answer.text
    assert (await connected.ask("tools/list")).status_code == 401
    assert (await connected.renew()).status_code == 400


async def test_the_centre_has_to_agree(ceo, program):
    body = {**program.asks(), "is_allowed": True}
    answer = await ceo.post("/assistant/connections", json=body)
    assert answer.json()["code"] == "assistant_off"


async def test_the_centre_changes_its_mind(ceo, connected):
    await ceo.patch("/centre/settings", json={"uses_assistant": False})
    answer = await connected.ask("tools/call", {"name": "today", "arguments": {}})
    assert answer.status_code == 403
    assert "not switched" in answer.json()["error"]["message"]


async def test_a_role_without_the_permission(own, ceo, log_in, program):
    await switch_on(ceo)
    admin = await log_in(own, RoleCode.ADMIN)
    body = {**program.asks(), "is_allowed": True}
    assert (await admin.post("/assistant/connections", json=body)).status_code == 403


# --- programs with a document ---------------------------------------------


async def test_a_program_with_a_document(ceo, anonymous, monkeypatch):
    await switch_on(ceo)
    told = {
        "client_id": DOCUMENT,
        "client_name": "Claude",
        "redirect_uris": ["http://localhost/callback"],
        "grant_types": ["authorization_code"],
    }
    asked = []

    async def fetch(address):
        asked.append(address)
        return json.dumps(told).encode()

    monkeypatch.setattr(clients, "_fetch", fetch)
    program = Program(anonymous, DOCUMENT)
    answer = await ceo.post("/assistant/connections/check", json=program.asks())
    assert answer.json()["is_proven"]
    assert answer.json()["site"] == "claude.example"
    code = (await allow(ceo, program))["code"]
    assert (await program.exchange(code)).status_code == 200
    assert asked == [DOCUMENT]  # the rest comes from the memory

    other = "https://thief.example/about.json"
    program = Program(anonymous, other)
    answer = await ceo.post("/assistant/connections/check", json=program.asks())
    assert answer.json()["code"] == "program_unknown"  # it speaks of Claude


async def test_addresses_of_documents():
    for address in (
        "https://claude.example",
        "https://claude.example:8443/a.json",
        "https://claude.example/../a.json",
        "https://me:secret@claude.example/a.json",
        "https://claude.example/a.json#x",
        "https://claude.example/a b",
    ):
        with pytest.raises(ApiError):
            clients._check(address)


async def test_documents_inside_our_network(monkeypatch):
    for inside in (
        "127.0.0.1",
        "10.0.0.5",
        "192.168.1.1",
        "169.254.169.254",
        "100.64.0.1",
        "::1",
        "fd00::1",
        "::ffff:10.0.0.5",
        "2002:7f00:1::",
        "224.0.0.1",
        "0.0.0.0",
    ):
        assert not outside.is_public(ipaddress.ip_address(inside)), inside
    assert outside.is_public(ipaddress.ip_address("93.184.215.14"))
    # A name that leads home.
    with pytest.raises(ApiError):
        await clients.find_client("https://localhost/about.json")


# --- the protocol ---------------------------------------------------------


async def test_the_newer_protocol(connected):
    found = (await connected.ask("server/discover")).json()["result"]
    assert found["resultType"] == "complete"
    assert MODERN in found["supportedVersions"]
    assert found["_meta"][f"{META}serverInfo"]["name"] == "tizm"

    listed = (await connected.ask("tools/list")).json()["result"]
    assert [tool["name"] for tool in listed["tools"]] == list(TOOLS)
    assert listed["cacheScope"] == "private"
    for tool in listed["tools"]:
        assert tool["annotations"]["readOnlyHint"]
        assert tool["inputSchema"]["additionalProperties"] is False
        assert len(tool["description"]) > 60


async def test_the_older_protocol(connected):
    hello = {
        "jsonrpc": "2.0",
        "id": 0,
        "method": "initialize",
        "params": {"protocolVersion": "2025-06-18", "capabilities": {}},
    }
    result = (await connected.send(hello)).json()["result"]
    assert result["protocolVersion"] == "2025-06-18"
    assert "resultType" not in result
    hello["params"]["protocolVersion"] = "1999-01-01"
    result = (await connected.send(hello)).json()["result"]
    assert result["protocolVersion"] == "2025-11-25"

    said = {"jsonrpc": "2.0", "method": "notifications/initialized"}
    answer = await connected.send(said)
    assert (answer.status_code, answer.content) == (202, b"")
    header = {"MCP-Protocol-Version": "2025-06-18"}
    ping = {"jsonrpc": "2.0", "id": "a", "method": "ping"}
    answer = (await connected.send(ping, header)).json()
    assert answer == {"jsonrpc": "2.0", "id": "a", "result": {}}
    call = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {"name": "today"},
    }
    assert not (await connected.send(call, header)).json()["result"]["isError"]


async def test_what_is_not_understood(connected):
    async def problem(answer, status, code):
        answer = await answer
        assert (answer.status_code, answer.json()["error"]["code"]) == (status, code)
        return answer.json()["error"]

    ask, send = connected.ask, connected.send
    await problem(ask("resources/list"), 404, -32601)
    await problem(ask("tools/call", {"name": "delete_all"}), 400, -32602)
    call = {"name": "today", "arguments": [1]}
    await problem(ask("tools/call", call), 400, -32602)
    # The headers have to repeat the body.
    for header in (
        {"MCP-Protocol-Version": "2025-06-18"},
        {"Mcp-Method": "tools/list"},
        {"Mcp-Name": "profit"},
    ):
        call = {"name": "today"}
        await problem(ask("tools/call", call, headers=header), 400, -32020)
    encoded = base64.b64encode(b"today").decode()
    header = {"Mcp-Name": f"=?base64?{encoded}?="}
    assert (await ask("tools/call", call, headers=header)).status_code == 200

    old = {f"{META}protocolVersion": "1900-01-01", f"{META}clientCapabilities": {}}
    header = {"MCP-Protocol-Version": "1900-01-01"}
    error = await problem(ask("tools/list", meta=old, headers=header), 400, -32022)
    assert MODERN in error["data"]["supported"]
    await problem(ask("tools/list", meta={}), 400, -32602)
    no_abilities = {f"{META}protocolVersion": MODERN}
    await problem(ask("tools/list", meta=no_abilities), 400, -32602)

    await problem(send(b"not json"), 400, -32700)
    await problem(send([{"jsonrpc": "2.0", "id": 1, "method": "ping"}]), 400, -32600)
    await problem(send(b"x" * 100_001), 413, -32600)


async def test_other_doors_are_closed(connected):
    header = {"Authorization": f"Bearer {connected.access}"}
    for method in ("GET", "DELETE"):
        answer = await connected.http.request(method, f"{ROOT}/mcp", headers=header)
        assert answer.status_code == 405
    # A page of another site in the browser of the same person.
    answer = await connected.ask("tools/list", headers={"Origin": "https://x.example"})
    assert answer.status_code == 403
    # The token of a program is good for nothing else, and the other way round.
    answer = await connected.http.get("/students", headers=header)
    assert answer.status_code == 401


async def test_the_token_of_a_person_is_not_for_programs(connected, ceo):
    token = ceo.headers["Authorization"].removeprefix("Bearer ")
    assert (await connected.ask("tools/list", token=token)).status_code == 401


async def test_not_too_fast(connected, monkeypatch):
    monkeypatch.setattr("apps.assistant.mcp.PER_MINUTE", 2)
    answers = [await connected.ask("tools/list") for _ in range(3)]
    assert [answer.status_code for answer in answers] == [200, 200, 429]


async def test_the_journal_knows_the_program(session, ceo, connected):
    await connected.use("find_students", name="Nobody")
    await connected.use("profit", month="yesterday")
    rows = (await ceo.get("/assistant/calls")).json()["items"]
    assert [row["tool"] for row in rows] == ["profit", "find_students", "today"]
    assert rows[0]["error"].startswith("Wrong arguments: month")
    assert rows[1]["arguments"] == {"name": "Nobody"}
    assert rows[1]["connection"]["name"] == "Claude"
    assert rows[1]["source"] == "mcp"

    connection = (
        await session.exec(
            select(AssistantConnection).where(AssistantConnection.site == "localhost")
        )
    ).one()
    calls = await session.exec(
        select(AssistantCall).where(AssistantCall.connection_id == connection.id)
    )
    assert len(calls.all()) == 2
    assert connected.refresh.split(".")[1] not in connection.refresh_hash
