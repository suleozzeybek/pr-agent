import threading

from pr_agent.jobqueue import PRQueue


def ev(number, sha):
    return {"repository": {"full_name": "o/r"}, "pull_request": {"number": number}, "sha": sha}


def test_coalesces_pending_events_per_pr():
    started, release = threading.Event(), threading.Event()
    handled = []

    def handler(event):
        handled.append(event["sha"])
        if event["sha"] == "a":  # ilk iş çalışırken yeni olaylar gelsin
            started.set()
            release.wait(5)
        return "ok"

    q = PRQueue(handler, log=lambda *_: None)
    assert q.submit(ev(1, "a"))
    started.wait(5)
    assert q.submit(ev(1, "b"))       # PR 1 için yeni bekleyen iş
    assert not q.submit(ev(1, "c"))   # b ile birleşir, sadece c işlenir
    assert q.submit(ev(2, "x"))       # başka PR ayrı iş
    release.set()
    q.join()
    assert handled == ["a", "c", "x"]


def test_worker_survives_crash():
    handled = []

    def handler(event):
        if event["sha"] == "boom":
            raise RuntimeError("boom")
        handled.append(event["sha"])

    q = PRQueue(handler, log=lambda *_: None)
    q.submit(ev(1, "boom"))
    q.submit(ev(2, "ok"))
    q.join()
    assert handled == ["ok"]
