import time
import pytest
from fastapi.testclient import TestClient
from parserapp import main, jobs


@pytest.fixture
def client(tmp_path, monkeypatch):
    q = jobs.Queue(tmp_path)
    monkeypatch.setattr(main, "queue", q)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    def process(item, folder, keep, stage, check):
        stage("download")
        stage("transcribe")
        item["transcript"] = [dict(start=65, end=70, text="搜索这段文字。")]
        stage("frames")

    monkeypatch.setattr(jobs.media, "process", process, raising=False)
    with TestClient(main.app, base_url="http://127.0.0.1") as c:
        yield c
    q.pool.shutdown()


def submit(c, **opts):
    return c.post(
        "/api/jobs",
        data={"text": "来自 https://example.org/page?utm_source=test", **opts},
    ).json()["id"]


def poll(c, job):
    for _ in range(200):
        r = c.get("/api/jobs/" + job).json()
        if r["status"] not in ("running", "queued"):
            return r
        time.sleep(0.01)
    raise AssertionError("job timeout")


def test_dedup_force_export(client, monkeypatch):
    calls = []

    def fetch(*args):
        calls.append(1)
        time.sleep(0.05)
        return dict(title="例子", body="<script>hello()</script>", raw={"name": "test"})

    monkeypatch.setattr(jobs.adapters, "fetch", fetch)
    a, b = submit(client), submit(client, text="https://example.org/page")
    result = [poll(client, k) for k in (a, b)]
    assert all(j["status"] == "done" for j in result), result
    assert len(calls) == 1 and sum(j["cached"] for j in result) == 1
    assert poll(client, submit(client))["cached"]
    assert not poll(client, submit(client, force=True))["cached"] and len(calls) == 2
    key = result[0]["item_id"]
    assert client.patch("/api/items/" + key, json={"favorite": True}).json()["favorite"]
    assert (
        len(client.get("/api/items", params={"q": "这段文字", "favorite": True}).json())
        == 1
    )
    md = client.get("/api/export?ids=" + key).text
    assert "01:05" in md and "<script>" not in md and "原链接" in md
    assert client.get("/api/export?format=json&ids=" + key).json()[0]["title"] == "例子"


def test_cancel_retry(client, monkeypatch):
    def fetch(*args):
        time.sleep(0.1)
        return dict(body="可公开阅读的内容")

    monkeypatch.setattr(jobs.adapters, "fetch", fetch)
    id = submit(client)
    client.post("/api/jobs/" + id + "/cancel")
    assert poll(client, id)["status"] == "cancelled"
    retry = client.post("/api/jobs/" + id + "/retry").json()
    assert poll(client, retry["id"])["status"] == "done"


def test_origin_and_file(client):
    assert (
        client.post("/api/jobs", headers={"Origin": "https://example.org"}).status_code
        == 403
    )
    assert client.get("/api/status", headers={"Host": "example.org"}).status_code == 400
    assert (
        client.post(
            "/api/jobs", files={"file": ("../../file.html", b"junk")}
        ).status_code
        == 400
    )
    r = client.post("/api/jobs", files={"file": ("../../file.wav", b"dummy")})
    assert poll(client, r.json()["id"])["status"] == "done"
    assert not list(main.queue.root.glob("*.wav"))
    assert client.get("/media/%2e%2e/library.sqlite3").status_code == 404


def test_desktop_session_and_overview(client, monkeypatch):
    monkeypatch.setenv("PARSER_SESSION", "local-test-window")
    assert client.get("/api/status").status_code == 403
    assert (
        client.get("/api/jobs", headers={"X-Shiye-Session": "wrong"}).status_code == 403
    )
    status = client.get("/api/status", headers={"X-Shiye-Session": "local-test-window"})
    assert status.json()["desktop"]
    assert "HttpOnly" in status.headers["set-cookie"]
    assert client.get("/api/jobs").json() == []
    monkeypatch.setattr(jobs.adapters, "fetch", lambda *_: {"body": "任务中心测试"})
    job = poll(client, submit(client))
    assert client.get("/api/jobs").json()[0]["id"] == job["id"]
    client.patch("/api/items/" + job["item_id"], json={"favorite": True})
    assert client.get("/api/overview").json() == dict(counts={"web": 1}, favorites=1)
    assert (
        client.get(
            "/api/items", headers={"Origin": "https://untrusted.example"}
        ).status_code
        == 403
    )


@pytest.mark.parametrize(
    "language,heading,body_heading",
    [
        ("zh", "一句话结论", "正文"),
        ("en", "Summary", "Text"),
        ("ja", "要点", "本文"),
        ("ko", "한 줄 요약", "본문"),
        ("unknown", "一句话结论", "正文"),
    ],
)
def test_export_language_per_request(
    client, monkeypatch, language, heading, body_heading
):
    monkeypatch.setattr(
        jobs.adapters, "fetch", lambda *_: dict(title="设置", body="打开笔记")
    )
    key = poll(client, submit(client))["item_id"]
    before = client.get("/api/items/" + key).json()
    result = client.get("/api/export", params={"ids": key, "lang": language})
    assert result.is_success
    assert (
        f"## {heading}\n" in result.text
        and f"## {body_heading}\n打开笔记" in result.text
    )
    assert result.text.startswith("# 设置\n")
    assert before == client.get("/api/items/" + key).json()
    assert client.get(
        "/api/export", params={"ids": key, "lang": language, "format": "json"}
    ).json() == [before]
