import hashlib
import hmac
import json

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from pr_agent.github import GitHubApp, verify_signature


def sign(secret, body):
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def test_signature():
    body = b'{"a": 1}'
    assert verify_signature("s3cret", body, sign("s3cret", body))
    assert not verify_signature("s3cret", body, sign("wrong", body))
    assert not verify_signature("s3cret", body, None)
    assert not verify_signature("s3cret", b'{"a": 2}', sign("s3cret", body))


def test_installation_token_and_comment():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
    seen = []

    def handler(request: httpx.Request):
        seen.append(request)
        if request.url.path == "/app/installations/42/access_tokens":
            return httpx.Response(201, json={"token": "ghs_test"})
        return httpx.Response(201, json={})

    http = httpx.Client(base_url="https://api.github.com", transport=httpx.MockTransport(handler))
    gh = GitHubApp("123", pem, http=http)

    assert gh.installation_token(42) == "ghs_test"
    app_jwt = seen[0].headers["Authorization"].removeprefix("Bearer ")
    claims = jwt.decode(app_jwt, key.public_key(), algorithms=["RS256"])
    assert claims["iss"] == "123" and claims["exp"] - claims["iat"] <= 600

    gh.comment("ghs_test", "o/r", 7, "hello")
    assert seen[1].url.path == "/repos/o/r/issues/7/comments"
    assert seen[1].headers["Authorization"] == "Bearer ghs_test"
    assert json.loads(seen[1].content) == {"body": "hello"}
