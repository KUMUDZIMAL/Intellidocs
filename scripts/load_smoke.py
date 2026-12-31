"""Lightweight load smoke test (Phase 14).

Logs in as the demo user and issues concurrent search requests, reporting
latency percentiles and status counts.

Usage:
    python scripts/load_smoke.py --requests 60 --concurrency 10
"""

from __future__ import annotations

import argparse
import asyncio
import os
import statistics
import time

import httpx


async def main() -> None:
    parser = argparse.ArgumentParser(description="IntelliDocs load smoke test")
    parser.add_argument("--base-url", default=os.getenv("BASE_URL", "http://localhost"))
    parser.add_argument("--email", default=os.getenv("DEMO_EMAIL", "demo@intellidocs.app"))
    parser.add_argument("--password", default=os.getenv("DEMO_PASSWORD", "DemoPassword123"))
    parser.add_argument("--requests", type=int, default=40)
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument("--query", default="What changed in revenue?")
    args = parser.parse_args()

    async with httpx.AsyncClient(base_url=args.base_url, timeout=60) as client:
        login = await client.post(
            "/api/v1/auth/login", json={"email": args.email, "password": args.password}
        )
        login.raise_for_status()
        csrf = client.cookies.get("id_csrf", "")
        me = (await client.get("/api/v1/auth/me")).json()
        workspaces = (
            await client.get(f"/api/v1/organizations/{me['active_org_id']}/workspaces")
        ).json()
        workspace_id = workspaces[0]["id"]

    latencies: list[float] = []
    statuses: dict[int, int] = {}

    async def one() -> None:
        async with httpx.AsyncClient(base_url=args.base_url, timeout=60) as client:
            client.cookies.set("id_access", login.cookies.get("id_access", ""))
            client.cookies.set("id_csrf", csrf)
            started = time.perf_counter()
            response = await client.post(
                f"/api/v1/workspaces/{workspace_id}/search",
                json={"query": args.query},
                headers={"x-csrf-token": csrf},
            )
            latencies.append((time.perf_counter() - started) * 1000)
            statuses[response.status_code] = statuses.get(response.status_code, 0) + 1

    semaphore = asyncio.Semaphore(args.concurrency)

    async def guarded() -> None:
        async with semaphore:
            await one()

    await asyncio.gather(*(guarded() for _ in range(args.requests)))
    ordered = sorted(latencies)
    p50 = statistics.median(ordered)
    p95 = ordered[int(len(ordered) * 0.95) - 1] if ordered else 0.0
    print(f"requests={args.requests} concurrency={args.concurrency}")
    print(f"statuses={statuses}")
    print(f"p50={p50:.1f}ms p95={p95:.1f}ms max={ordered[-1]:.1f}ms")


if __name__ == "__main__":
    asyncio.run(main())
