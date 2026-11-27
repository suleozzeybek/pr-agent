"""GitHub App kimlik doğrulaması, webhook imza kontrolü ve PR yorumu."""

import hashlib
import hmac
import time

import httpx
import jwt

API = "https://api.github.com"


def verify_signature(secret: str, body: bytes, header: str | None) -> bool:
    """`X-Hub-Signature-256` başlığını doğrular (sabit zamanlı karşılaştırma)."""
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(header.removeprefix("sha256="), expected)


class GitHubApp:
    def __init__(self, app_id: str, private_key: str, http: httpx.Client | None = None):
        self.app_id = app_id
        self.private_key = private_key
        self.http = http or httpx.Client(base_url=API, timeout=30)

    def _app_jwt(self) -> str:
        now = int(time.time())
        # iat 60 sn geriye: saat kayması toleransı. GitHub en fazla 10 dk kabul eder.
        payload = {"iat": now - 60, "exp": now + 540, "iss": self.app_id}
        return jwt.encode(payload, self.private_key, algorithm="RS256")

    def installation_token(self, installation_id: int) -> str:
        """Kısa ömürlü (1 saat) kurulum token'ı alır."""
        r = self.http.post(
            f"/app/installations/{installation_id}/access_tokens",
            headers={"Authorization": f"Bearer {self._app_jwt()}",
                     "Accept": "application/vnd.github+json"},
        )
        r.raise_for_status()
        return r.json()["token"]

    def comment(self, token: str, repo_full_name: str, pr_number: int, body: str) -> None:
        r = self.http.post(
            f"/repos/{repo_full_name}/issues/{pr_number}/comments",
            headers={"Authorization": f"Bearer {token}",
                     "Accept": "application/vnd.github+json"},
            json={"body": body},
        )
        r.raise_for_status()

    def clone_url(self, repo_full_name: str, token: str | None = None) -> str:
        auth = f"x-access-token:{token}@" if token else ""
        return f"https://{auth}github.com/{repo_full_name}.git"
