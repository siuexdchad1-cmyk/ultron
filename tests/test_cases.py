from evals.run import load


def test_case_ids_are_unique_and_complete():
    cases = load()
    assert len({c["id"] for c in cases}) == len(cases)
    assert all(c["input"] and c["category"] for c in cases)
