from evals.publish import fair_test


def rows(correct, status="answered"):
    kinds = [("a", "direct", "en"), ("b", "unanswerable", "de")]
    return [
        {"id": i, "type": kind, "language": code, "repeat": n, "correct": correct, "seconds": 1,
         "tokens": 5, "status": status, "text": "",
         "reason": "right" if correct else "wrong number"}
        for i, kind, code in kinds for n in (1, 2, 3)
    ]  # fmt: skip


def test_fair_test_counts_questions_once_and_convincing_mistakes():
    found = fair_test({"ours": rows(True), "other": rows(False), "silent": rows(False, "failed")})
    ours, other = found["systems"]["ours"], found["systems"]["other"]
    assert (ours["n_questions"], ours["n_answers"], ours["share_correct"]) == (2, 6, 1)
    assert (ours["n_confidently_wrong"], other["n_confidently_wrong"]) == (0, 6)
    assert found["systems"]["silent"]["n_confidently_wrong"] == 0
    assert found["agent_minus"]["other"] == (1, 1, 1)
