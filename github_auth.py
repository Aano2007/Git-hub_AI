from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from pathlib import Path
from typing import Any

import httpx
import jwt


def generate_github_app_jwt(
    app_id: str | int,
    private_key_path: str | Path,
    *,
    ttl_seconds: int = 9 * 60,
    now_epoch_seconds: int | None = None,
) -> str:
    """
    Generate a GitHub App JSON Web Token (JWT) for authenticating as the App.

    GitHub requires:
    - RS256
    - iat within a short clock skew window
    - exp no more than 10 minutes in the future
    """
    now = int(time.time()) if now_epoch_seconds is None else int(now_epoch_seconds)
    iat = now - 60
    exp = now + int(ttl_seconds)
    if exp - now > 10 * 60:
        raise ValueError("ttl_seconds must be <= 600 (10 minutes) for GitHub App JWTs")

    key_pem = Path(private_key_path).read_text(encoding="utf-8")
    payload = {"iat": iat, "exp": exp, "iss": str(app_id)}
    token = jwt.encode(payload, key_pem, algorithm="RS256")
    return token if isinstance(token, str) else token.decode("utf-8")


async def request_installation_access_token(
    installation_id: int,
    app_jwt: str,
    *,
    base_url: str = "https://api.github.com",
    http_client: httpx.AsyncClient | None = None,
    github_api_version: str = "2022-11-28",
) -> dict[str, Any]:
    """
    Exchange the GitHub App JWT for an Installation Access Token.

    Returns the full JSON response payload from GitHub (includes 'token', 'expires_at', etc.).
    """
    url = f"{base_url.rstrip('/')}/app/installations/{installation_id}/access_tokens"
    headers = {
        "Authorization": f"Bearer {app_jwt}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": github_api_version,
    }

    if http_client is None:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, headers=headers)
    else:
        resp = await http_client.post(url, headers=headers)

    resp.raise_for_status()
    return resp.json()


async def post_pr_comment(
    review_markdown: str,
    repo_full_name: str,
    pr_number: int,
    *,
    installation_access_token: str | None = None,
    base_url: str = "https://api.github.com",
    http_client: httpx.AsyncClient | None = None,
    github_api_version: str = "2022-11-28",
) -> dict[str, Any]:
    """
    Post a review comment (markdown) to a pull request as an issue comment.

    Requires an Installation Access Token (for the relevant installation).
    """
    token = installation_access_token
    if not token:
        raise ValueError("installation_access_token is required to post PR comments")

    url = f"{base_url.rstrip('/')}/repos/{repo_full_name}/issues/{pr_number}/comments"
    headers = {
        "Authorization": f"token {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": github_api_version,
    }
    payload = {"body": review_markdown}

    if http_client is None:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
    else:
        resp = await http_client.post(url, headers=headers, json=payload)

    resp.raise_for_status()
    return resp.json()


def verify_webhook_signature_256(
    webhook_secret: str | bytes,
    body: bytes,
    x_hub_signature_256: str | None,
) -> bool:
    """
    Verify GitHub webhook signature from the X-Hub-Signature-256 header.

    Header format: "sha256=<hex_digest>".
    """
    if not x_hub_signature_256:
        return False

    prefix = "sha256="
    if not x_hub_signature_256.startswith(prefix):
        return False

    their_sig = x_hub_signature_256[len(prefix) :].strip()
    if not their_sig:
        return False

    secret_bytes = (
        webhook_secret.encode("utf-8") if isinstance(webhook_secret, str) else webhook_secret
    )
    our_sig = hmac.new(secret_bytes, body, hashlib.sha256).hexdigest()
    return secrets.compare_digest(our_sig, their_sig)


def require_valid_webhook_signature_256(
    webhook_secret: str | bytes,
    body: bytes,
    x_hub_signature_256: str | None,
) -> None:
    """
    Convenience helper for webhook endpoints: raise if signature is invalid.
    """
    if not verify_webhook_signature_256(webhook_secret, body, x_hub_signature_256):
        raise PermissionError("Invalid X-Hub-Signature-256 webhook signature")

