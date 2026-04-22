from __future__ import annotations

import json
import os
from typing import Any

import httpx
from fastapi import FastAPI, Header, HTTPException, Request, Response

from github_auth import (
    generate_github_app_jwt,
    post_pr_comment,
    request_installation_access_token,
    require_valid_webhook_signature_256,
)
from reviewer import review_diff


app = FastAPI()


async def _fetch_pr_diff(
    repo_full_name: str,
    pr_number: int,
    installation_access_token: str,
    *,
    base_url: str = "https://api.github.com",
) -> str:
    url = f"{base_url.rstrip('/')}/repos/{repo_full_name}/pulls/{pr_number}"
    headers = {
        "Authorization": f"token {installation_access_token}",
        "Accept": "application/vnd.github.v3.diff",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.get(url, headers=headers)
    resp.raise_for_status()
    return resp.text


@app.post("/webhook")
async def webhook(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None, alias="X-Hub-Signature-256"),
    x_github_event: str | None = Header(default=None, alias="X-GitHub-Event"),
) -> Response:
    webhook_secret = os.getenv("GITHUB_WEBHOOK_SECRET", "")
    if not webhook_secret:
        raise HTTPException(status_code=500, detail="Missing GITHUB_WEBHOOK_SECRET")

    raw_body = await request.body()
    try:
        require_valid_webhook_signature_256(webhook_secret, raw_body, x_hub_signature_256)
    except PermissionError as e:
        raise HTTPException(status_code=401, detail=str(e)) from e

    if x_github_event != "pull_request":
        return Response(content="ignored", media_type="text/plain")

    try:
        payload: dict[str, Any] = json.loads(raw_body.decode("utf-8"))
    except Exception as e:
        raise HTTPException(status_code=400, detail="Invalid JSON body") from e

    action = payload.get("action")
    if action not in {"opened", "reopened", "synchronize"}:
        return Response(content="ignored", media_type="text/plain")

    installation_id = int(payload["installation"]["id"])
    repo_full_name = payload["repository"]["full_name"]
    pr_number = int(payload["pull_request"]["number"])

    app_id = os.getenv("GITHUB_APP_ID")
    private_key_path = os.getenv("GITHUB_PRIVATE_KEY_PATH")
    if not app_id or not private_key_path:
        raise HTTPException(
            status_code=500,
            detail="Missing GITHUB_APP_ID or GITHUB_PRIVATE_KEY_PATH",
        )

    app_jwt = generate_github_app_jwt(app_id, private_key_path)
    token_payload = await request_installation_access_token(installation_id, app_jwt)
    installation_token = token_payload["token"]

    diff = await _fetch_pr_diff(repo_full_name, pr_number, installation_token)

    review_md = review_diff(diff)
    await post_pr_comment(
        review_md,
        repo_full_name,
        pr_number,
        installation_access_token=installation_token,
    )

    # For testing: return the diff string
    return Response(content=diff, media_type="text/plain")

