from backend.pipeline import run_pipeline


def test_run_pipeline_seeded_repo(seeded_repo):
    results = run_pipeline(str(seeded_repo))
    assert isinstance(results, list)
    assert 10 <= len(results) <= 20
