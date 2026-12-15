import threading

from scrapers import run_scheduled
from scrapers.core.base import BaseScraper
from scrapers.pipeline import Job, run_jobs, summarize, summary_markdown
from scrapers.tests.fakes import THREADS, fake


def test_run_jobs_parallel_by_source_and_records_errors() -> None:
    THREADS.clear()
    scrapers = {"a": fake("a", 3), "b": fake("b", 2, fail_on="Punch")}
    jobs = [Job("automobile", s, q, "Delhi") for s in scrapers for q in ("Nexon", "Punch")]
    results = run_jobs(jobs, scrapers, save=False)

    assert [(r.job.source, r.job.query, r.found, r.error) for r in results] == [
        ("a", "Nexon", 3, None), ("a", "Punch", 3, None),
        ("b", "Nexon", 2, None), ("b", "Punch", 0, "RuntimeError: site changed"),
    ]
    # each source's searches ran in order on a single thread
    assert all(len(t) == 1 for t in THREADS.values())

    summary = summarize(results)
    assert (summary["a"].found, summary["b"].found, len(summary["b"].errors)) == (6, 2, 1)
    md = summary_markdown("Run", summary)
    assert "| b | 2 | 2 | 0 | 0 | 1 |" in md and "site changed" in md


def test_limit_passed_through() -> None:
    results = run_jobs([Job("automobile", "a", "Nexon", limit=2)], {"a": fake("a", 10)},
                       save=False)
    assert results[0].found == 2


def test_build_jobs_from_config() -> None:
    config = {"automobile": {"limit": 5, "cities": ["Delhi", "Pune"], "queries": ["A", "B"]}}
    jobs, scrapers = run_scheduled.build_jobs(config)
    assert set(scrapers) == {"cars24", "cardekho", "spinny"}
    assert len(jobs) == 3 * 2 * 2 and all(j.limit == 5 for j in jobs)


def test_run_scheduled_exit_code_alerts_on_empty_source(monkeypatch, tmp_path, capsys) -> None:
    cfg = tmp_path / "popular.toml"
    cfg.write_text('[automobile]\ncities = ["Delhi"]\nqueries = ["Nexon"]\n')
    monkeypatch.setattr(run_scheduled, "scrapers_for",
                        lambda category: {"good": fake("good", 2), "broken": fake("broken", 0)})
    summary_file = tmp_path / "summary.md"
    step_summary = tmp_path / "step.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(step_summary))

    code = run_scheduled.main(["--config", str(cfg), "--no-save", "--summary-file", str(summary_file)])

    assert code == 1
    text = summary_file.read_text()
    assert "no results from broken" in text and "| broken ⚠️ |" in text
    assert step_summary.read_text() == text


def test_run_scheduled_ok_and_bad_config(monkeypatch, tmp_path) -> None:
    cfg = tmp_path / "popular.toml"
    cfg.write_text('[automobile]\nqueries = ["Nexon"]\n')
    monkeypatch.setattr(run_scheduled, "scrapers_for", lambda category: {"good": fake("good", 2)})
    assert run_scheduled.main(["--config", str(cfg), "--no-save"]) == 0
    cfg.write_text('[nothing]\nqueries = ["x"]\n')
    monkeypatch.setattr(run_scheduled, "scrapers_for", lambda category: {})
    assert run_scheduled.main(["--config", str(cfg), "--no-save"]) == 2


def test_default_config_is_valid() -> None:
    import tomllib
    jobs, _ = run_scheduled.build_jobs(tomllib.loads(run_scheduled.DEFAULT_CONFIG.read_text()))
    assert len(jobs) == 3 * 10 * 6


def test_sources_run_at_the_same_time() -> None:
    # Each fake waits until both sources are inside search(); this only passes
    # if the two sources really run concurrently.
    barrier = threading.Barrier(2, timeout=5)

    def waiting(source):
        class Waiting(BaseScraper):
            def search(self, query, city=None, pincode=None, *, limit=100):
                barrier.wait()
                return []
        Waiting.source = source
        return Waiting

    scrapers = {"a": waiting("a"), "b": waiting("b")}
    results = run_jobs([Job("automobile", s, "Nexon") for s in scrapers], scrapers, save=False)
    assert [r.error for r in results] == [None, None]
