import argparse
import asyncio

import pytest

from semantic_tiers_eval import cli, data as warehouse
from semantic_tiers_eval import runlog
from tests.helpers import make_data_dir


@pytest.fixture
def data(tmp_path):
    d = make_data_dir(tmp_path)
    (d / warehouse.CHECKSUM).write_text(f"{warehouse.warehouse_sha256(d)}  warehouse.duckdb\n")
    return d


def test_parse_tiers():
    assert cli.parse_tiers("0-3") == [0, 1, 2, 3]
    assert cli.parse_tiers("2,0") == [0, 2]
    with pytest.raises(argparse.ArgumentTypeError):
        cli.parse_tiers("4")


def test_warehouse_must_be_the_expected_build(data):
    assert warehouse.warehouse_problem(data) is None
    (data / warehouse.CHECKSUM).write_text("0" * 64 + "  warehouse.duckdb\n")
    assert "not the build" in warehouse.warehouse_problem(data)
    (data / "warehouse.duckdb").unlink()
    assert "fetch-data" in warehouse.warehouse_problem(data)


def test_batch_refuses_uncommitted_changes(data, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(runlog, "git_info", lambda path, ignore=(): {"commit": "abc", "dirty": True})
    monkeypatch.setattr(cli, "run_batch", lambda *a: pytest.fail("must not run"))
    with pytest.raises(SystemExit, match="uncommitted changes"):
        cli.main(["batch", "c01", "--tiers", "0", "--repeats", "1", "-y", "--model", "scripted",
                  "--data-dir", str(data), "--log-dir", str(tmp_path / "logs")])


def test_git_info_leaves_out_the_run_logs(tmp_path):
    import subprocess
    repo = tmp_path / "repo"
    (repo / "logs").mkdir(parents=True)
    for args in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
        subprocess.run(["git", "-C", str(repo), *args], check=True)
    (repo / "a.txt").write_text("a")
    subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-qm", "init"], check=True)
    (repo / "logs" / "experiments.jsonl").write_text("{}\n")
    assert runlog.git_info(repo, ignore=[repo / "logs"])["dirty"] is False
    assert runlog.git_info(repo)["dirty"] is True
    # a run logging to logs/pilot while logs/experiments.jsonl has changed: neither counts
    (repo / "logs" / "pilot").mkdir()
    (repo / "logs" / "pilot" / "experiments.jsonl").write_text("{}\n")
    assert runlog.git_info(repo, ignore=[repo / "logs", repo / "logs" / "pilot"])["dirty"] is False
    (repo / "a.txt").write_text("changed")
    assert runlog.git_info(repo, ignore=[repo / "logs"])["dirty"] is True


def test_batch_runs_share_one_model_and_close_it_once_at_the_end(data, tmp_path):
    from tests.helpers import ScriptedModel, submit

    args = argparse.Namespace(data_dir=data, log_dir=tmp_path / "logs", model="scripted", temperature=None, max_cost=None)
    q = {"id": "c01", "question": "How many orders are there?"}
    model = ScriptedModel(submit(60), submit(60), submit(60))
    records = asyncio.run(cli.with_model(model, lambda m: cli.run_batch([(q, 0), (q, 1), (q, 2)], m, args)))
    assert [r["end"] for r in records] == ["submitted"] * 3 and not any(r.get("error") for r in records)
    assert model.closed
