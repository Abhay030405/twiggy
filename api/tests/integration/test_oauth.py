import base64
import hashlib
import secrets
from urllib.parse import parse_qs, urlsplit

from api.tests.integration.test_account import mcp, ready

CALLBACK = "https://claude.ai/api/mcp/auth_callback"


def pkce():
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode()).digest()
    return verifier, base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


def register(client, uris=(CALLBACK,)):
    response = client.post(
        "/oauth/register", json={"client_name": "Claude", "redirect_uris": list(uris)}
    )
    return response


def start(client, client_id, challenge, redirect=CALLBACK, **extra):
    return client.get(
        "/oauth/authorize",
        params=dict(
            response_type="code",
            client_id=client_id,
            redirect_uri=redirect,
            code_challenge=challenge,
            code_challenge_method="S256",
            state="xyz",
            scope="read cart order",
            **extra,
        ),
        follow_redirects=False,
    )


def approve(client, member, client_id, challenge):
    """Run the browser half and return the code sent back to the client."""
    response = start(client, client_id, challenge)
    assert response.status_code == 302
    request_id = parse_qs(urlsplit(response.headers["location"]).query)["request"][0]
    shown = member("oauth/requests/" + request_id, "GET")
    assert shown == {"client": "Claude", "redirect_host": "claude.ai", "scope": "order"}
    redirect = member("oauth/requests/" + request_id, allow=True)["redirect"]
    assert redirect.startswith(CALLBACK + "?")
    query = parse_qs(urlsplit(redirect).query)
    assert query["state"] == ["xyz"]
    return query["code"][0], request_id


def trade(client, client_id, **form):
    return client.post("/oauth/token", data=dict(client_id=client_id, **form))


def test_discovery_points_mcp_clients_to_sign_in(client):
    response = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "ping"})
    assert response.status_code == 401
    challenge = response.headers["www-authenticate"]
    assert challenge.startswith("Bearer ") and "resource_metadata=" in challenge
    meta = client.get("/.well-known/oauth-protected-resource").json()
    assert meta["resource"].endswith("/mcp")
    assert client.get("/.well-known/oauth-protected-resource/mcp").json() == meta
    server = client.get("/.well-known/oauth-authorization-server").json()
    assert meta["authorization_servers"] == [server["issuer"]]
    assert server["code_challenge_methods_supported"] == ["S256"]
    assert server["token_endpoint_auth_methods_supported"] == ["none"]
    assert server["registration_endpoint"].endswith("/oauth/register")


def test_connector_signs_in_refreshes_and_is_revoked(client, browser):
    member = ready(browser())
    client_id = register(client).json()["client_id"]
    verifier, challenge = pkce()
    code, _ = approve(client, member, client_id, challenge)

    # The wrong verifier spends the code, so a stolen code is worth one guess.
    assert trade(
        client,
        client_id,
        grant_type="authorization_code",
        code=code,
        redirect_uri=CALLBACK,
        code_verifier=pkce()[0],
    ).json()["error"] == "invalid_grant"
    assert trade(
        client,
        client_id,
        grant_type="authorization_code",
        code=code,
        redirect_uri=CALLBACK,
        code_verifier=verifier,
    ).json()["error"] == "invalid_grant"

    verifier, challenge = pkce()
    code, _ = approve(client, member, client_id, challenge)
    tokens = trade(
        client,
        client_id,
        grant_type="authorization_code",
        code=code,
        redirect_uri=CALLBACK,
        code_verifier=verifier,
    )
    assert tokens.status_code == 200 and tokens.headers["cache-control"] == "no-store"
    body = tokens.json()
    assert body["token_type"] == "Bearer" and body["scope"] == "order"
    first = body["access_token"]
    assert mcp(client, first, "get_profile")["structuredContent"]["city"] == "Bengaluru"
    # A code works once.
    assert trade(
        client,
        client_id,
        grant_type="authorization_code",
        code=code,
        redirect_uri=CALLBACK,
        code_verifier=verifier,
    ).json()["error"] == "invalid_grant"

    # Refreshing rotates both tokens and ends the old access token.
    renewed = trade(
        client, client_id, grant_type="refresh_token", refresh_token=body["refresh_token"]
    ).json()
    second = renewed["access_token"]
    assert second != first and renewed["refresh_token"] != body["refresh_token"]
    gone = client.post(
        "/mcp",
        headers={"Authorization": "Bearer " + first},
        json={"jsonrpc": "2.0", "id": 1, "method": "ping"},
    )
    assert gone.status_code == 401
    assert trade(
        client, client_id, grant_type="refresh_token", refresh_token=body["refresh_token"]
    ).json()["error"] == "invalid_grant"
    assert mcp(client, second, "get_profile")["structuredContent"]["city"] == "Bengaluru"

    # The connector is an ordinary assistant in Account, and revoking it is final.
    [item] = member("assistant/tokens", "GET")["assistants"]
    assert item["name"] == "Claude" and item["scope"] == "order"
    assert member("assistant/tokens/" + item["id"], "DELETE")["revoked"]
    assert trade(
        client,
        client_id,
        grant_type="refresh_token",
        refresh_token=renewed["refresh_token"],
    ).json()["error"] == "invalid_grant"


def test_only_a_signed_in_member_can_allow(client, browser):
    client_id = register(client).json()["client_id"]
    _, challenge = pkce()
    location = start(client, client_id, challenge).headers["location"]
    request_id = parse_qs(urlsplit(location).query)["request"][0]
    guest = browser()
    assert guest.send("GET", "oauth/requests/" + request_id).status_code == 403
    # An assistant token cannot approve a sign-in, its own or anyone else's.
    member = ready(browser())
    token = member("token", name="Helper", scope="order")["token"]
    response = client.post(
        "/api/oauth/requests/" + request_id,
        headers={"Authorization": "Bearer " + token},
        json={"allow": True},
    )
    assert response.status_code == 403
    # Saying no sends the client an error, and the request is gone.
    denied = member("oauth/requests/" + request_id, allow=False)["redirect"]
    assert parse_qs(urlsplit(denied).query)["error"] == ["access_denied"]
    assert member.send("GET", "oauth/requests/" + request_id).status_code == 404


def test_registration_and_authorize_reject_unsafe_input(client):
    assert register(client, ["http://evil.example/cb"]).status_code == 400
    loopback = register(client, ["http://localhost/callback"]).json()["client_id"]
    _, challenge = pkce()
    # A loopback client may use any port, but nothing else may change.
    assert start(
        client, loopback, challenge, redirect="http://localhost:3118/callback"
    ).status_code == 302
    assert start(
        client, loopback, challenge, redirect="http://localhost:3118/other"
    ).status_code == 400
    client_id = register(client).json()["client_id"]
    assert start(
        client, client_id, challenge, redirect="https://evil.example/cb"
    ).status_code == 400
    assert start(client, "twc_unknown", challenge).status_code == 400
    plain = client.get(
        "/oauth/authorize",
        params=dict(
            response_type="code",
            client_id=client_id,
            redirect_uri=CALLBACK,
            code_challenge=challenge,
            code_challenge_method="plain",
            state="s",
        ),
        follow_redirects=False,
    )
    assert plain.status_code == 302
    assert parse_qs(urlsplit(plain.headers["location"]).query)["error"] == [
        "invalid_request"
    ]
