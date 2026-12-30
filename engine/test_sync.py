"""sync.remap_forecasts: citation ids follow the rows to their new database ids."""
import json

import pytest

from engine import sync


def test_remap_forecasts():
    fc = [{"loan_id": "L01", "drivers": [{"signal_ids": [1, 2], "evidence_ids": [7]}, {"label": "no ids"}]},
          {"loan_id": "L02", "drivers": [{"signal_ids": [3, 99], "evidence_ids": []}]}]
    old = {"signals": [1, 2, 3], "evidence": [7]}
    new = {"signals": [101, 102, 103], "evidence": [507]}
    out = sync.remap_forecasts(fc, old, new)
    assert out[0]["drivers"][0] == {"signal_ids": [101, 102], "evidence_ids": [507]}
    assert out[0]["drivers"][1] == {"label": "no ids"}
    assert out[1]["drivers"][0]["signal_ids"] == [103, 99]  # unknown ids are left alone
    assert fc[0]["drivers"][0]["signal_ids"] == [1, 2]  # input not mutated


def test_remap_keeps_signal_and_evidence_spaces_apart():
    fc = [{"drivers": [{"signal_ids": [5], "evidence_ids": [5]}]}]
    out = sync.remap_forecasts(fc, {"signals": [5], "evidence": [5]}, {"signals": [50], "evidence": [500]})
    assert out[0]["drivers"][0] == {"signal_ids": [50], "evidence_ids": [500]}


def test_remap_covers_chart_events():
    fc = [{"drivers": [], "metrics": {"icr": {"forecast": [{"events": [{"signal_ids": [1], "evidence_ids": [7]}]}, {}]}, "ltv": None}}]
    out = sync.remap_forecasts(fc, {"signals": [1], "evidence": [7]}, {"signals": [101], "evidence": [507]})
    assert out[0]["metrics"]["icr"]["forecast"][0]["events"][0] == {"signal_ids": [101], "evidence_ids": [507]}


def _run(tmp_path, monkeypatch, decided):
    (tmp_path / "runs.json").write_text(json.dumps([{"id": "run-1"}]), encoding="utf-8")
    monkeypatch.setenv("SUPABASE_URL", "http://db.invalid")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test")
    calls = []

    def call(method, url, **kw):
        calls.append(method if method != "DELETE" else "DELETE " + url.rsplit("/", 1)[-1].split("?")[0])
        return [{"id": 1}] if method == "GET" and decided else []

    monkeypatch.setattr(sync, "_call", call)
    return calls


def test_push_keeps_analyst_decisions(tmp_path, monkeypatch):
    calls = _run(tmp_path, monkeypatch, decided=True)
    with pytest.raises(RuntimeError, match="analyst decision"):
        sync.push(str(tmp_path))
    assert calls == ["GET"]  # refused before anything was written or deleted
    sync.push(str(tmp_path), force=True)
    assert [c for c in calls if c.startswith("DELETE")][0] == "DELETE forecasts"  # a half-deleted run must not look complete


def test_push_resyncs_an_undecided_run(tmp_path, monkeypatch):
    calls = _run(tmp_path, monkeypatch, decided=False)
    sync.push(str(tmp_path))
    assert [c for c in calls if c.startswith("DELETE")][0] == "DELETE forecasts"  # a half-deleted run must not look complete
