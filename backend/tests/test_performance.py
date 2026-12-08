"""Performance smoke test for the main path.

The real API is booted on a loopback port (no TestClient shortcuts) and the
signup → direct chat → send message → read messages path is driven from several
threads at once. The test fails if any request errors or if the p95 latency of
a whole flow leaves the budget.
"""

import concurrent.futures
import statistics
import threading
import time

import httpx
import pytest
import uvicorn

PORT = 8765
BASE_URL = f"http://127.0.0.1:{PORT}"
CONCURRENCY = 8
FLOWS = 30
P95_BUDGET_MS = 3000


@pytest.fixture(scope="module")
def live_api():
    from app.main import app

    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    deadline = time.time() + 30
    while time.time() < deadline and not server.started:
        time.sleep(0.05)
    assert server.started, "the API did not start"

    yield BASE_URL

    server.should_exit = True
    thread.join(timeout=10)


def _signup(client, phone: str, name: str) -> dict:
    requested = client.post("/api/auth/request-code", json={"phone": phone})
    requested.raise_for_status()
    code = requested.json()["dev_code"]
    verified = client.post(
        "/api/auth/verify", json={"phone": phone, "code": code, "name": name}
    )
    verified.raise_for_status()
    return verified.json()


def _flow(base_url: str, index: int, peer_id: str) -> float:
    started = time.perf_counter()
    with httpx.Client(base_url=base_url, timeout=20) as client:
        user = _signup(client, f"+9665{index:08d}", f"حمل {index}")
        headers = {"Authorization": f"Bearer {user['token']}"}

        opened = client.post(
            "/api/chats/direct", json={"user_id": peer_id}, headers=headers
        )
        opened.raise_for_status()
        chat_id = (opened.json().get("conversation") or opened.json())["id"]

        sent = client.post(
            f"/api/chats/{chat_id}/messages",
            json={"kind": "text", "body": "تحميل"},
            headers=headers,
        )
        sent.raise_for_status()

        messages = client.get(f"/api/chats/{chat_id}/messages", headers=headers)
        messages.raise_for_status()
        assert messages.json()["messages"], "the sent message was not readable"

    return (time.perf_counter() - started) * 1000


def test_main_path_stays_fast_under_concurrent_load(live_api):
    with httpx.Client(base_url=live_api, timeout=20) as client:
        peer = _signup(client, "+966500000999", "قرين التحميل")

    with concurrent.futures.ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
        durations = list(
            pool.map(lambda index: _flow(live_api, index, peer["user"]["id"]), range(FLOWS))
        )

    durations.sort()
    p50 = statistics.median(durations)
    p95 = durations[int(len(durations) * 0.95) - 1]
    print(
        f"\n{FLOWS} flows / {CONCURRENCY} workers — "
        f"p50 {p50:.0f} ms, p95 {p95:.0f} ms, max {durations[-1]:.0f} ms"
    )

    assert p95 < P95_BUDGET_MS, f"p95 {p95:.0f} ms exceeds the {P95_BUDGET_MS} ms budget"
