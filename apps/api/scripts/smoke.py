"""Post-deploy smoke test.

Run against a running stack (host venv or the api container):
    python -m scripts.smoke --base-url https://app.example.com
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys

import httpx


async def main() -> int:
    parser = argparse.ArgumentParser(description="IntelliDocs post-deploy smoke test")
    parser.add_argument("--base-url", default=os.getenv("SMOKE_BASE_URL", "http://localhost"))
    parser.add_argument("--email", default=os.getenv("SMOKE_EMAIL", "demo@intellidocs.app"))
    parser.add_argument("--password", default=os.getenv("SMOKE_PASSWORD", "DemoPassword123"))
    args = parser.parse_args()

    async with httpx.AsyncClient(base_url=args.base_url, timeout=20) as client:
        health = await client.get("/health")
        print("health", health.status_code, health.text[:120])
        if health.status_code != 200:
            return 1

        login = await client.post(
            "/api/v1/auth/login",
            json={"email": args.email, "password": args.password},
        )
        print("login", login.status_code)
        if login.status_code != 200:
            return 1

        me = await client.get("/api/v1/auth/me")
        print("me", me.status_code, me.json().get("user", {}).get("email"))
        if me.status_code != 200:
            return 1

        org_id = me.json()["active_org_id"]
        workspaces = await client.get(f"/api/v1/organizations/{org_id}/workspaces")
        print("workspaces", workspaces.status_code, len(workspaces.json()))
        if workspaces.status_code != 200:
            return 1

        usage = await client.get(f"/api/v1/organizations/{org_id}/usage")
        print("usage", usage.status_code, usage.json().get("plan"))
        if usage.status_code != 200:
            return 1

    print("smoke OK")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
