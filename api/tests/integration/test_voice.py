import base64
import json

import httpx

from api.app import voice


def test_optional_voice(browser, client, monkeypatch):
    b = browser()
    monkeypatch.delenv("SARVAM_KEY_FILE", raising=False)
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    assert b("voice", "GET") == {"enabled": False}
    assert b.send("POST", "voice/speak", text="hello").status_code == 503
    monkeypatch.setenv("SARVAM_API_KEY", "test-only")
    seen = []
    wav = b"RIFF1234WAVEtest"

    async def reply(self, url, **kwargs):
        seen.append(kwargs)
        data = (
            {"audios": [base64.b64encode(wav).decode()]}
            if url.endswith("speech")
            else {"transcript": "ek dosa"}
        )
        return httpx.Response(200, request=httpx.Request("POST", url), json=data)

    monkeypatch.setattr(httpx.AsyncClient, "post", reply)
    headers = {"X-Twiggy": "web", "Content-Type": "audio/webm"}
    client.cookies.set("twiggy", b.cookie)
    result = client.post("/api/voice/transcribe", headers=headers, content=b"sample")
    assert result.json() == {"text": "ek dosa"}
    assert (
        client.post(
            "/api/voice/transcribe",
            headers=headers,
            content=b"x" * (2 * 1024 * 1024 + 1),
        ).status_code
        == 413
    )
    result = b.send("POST", "voice/speak", text="ek dosa")
    assert result.content == wav
    assert seen[0]["data"]["mode"] == "codemix"
    assert seen[1]["json"]["target_language_code"] == "hi-IN"
    assert all(b.cookie not in json.dumps(x, default=str) for x in seen)
    assert not b("state", "GET")["cart"]["lines"]


def test_voice_failure(browser, monkeypatch):
    b = browser()
    monkeypatch.setenv("SARVAM_API_KEY", "secret")

    async def timeout(*args, **kwargs):
        raise httpx.ReadTimeout("secret")

    monkeypatch.setattr(httpx.AsyncClient, "post", timeout)
    result = b.send("POST", "voice/speak", text="order")
    assert result.status_code == 502 and "secret" not in result.text
