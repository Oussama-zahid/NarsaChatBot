"""Questions à revoir, tirées des journaux JSON (evaluation/candidates.py)."""

import json

from evaluation.candidates import decode_line, find_candidates, read_events


def query(request_id: str, question: str, outcome: str = "answered") -> str:
    record = {"event": "query", "request_id": request_id, "question": question, "outcome": outcome, "cited": []}
    return json.dumps(record, ensure_ascii=False)


def feedback(answer_request_id: str, rating: str | None, reported: bool = False, comment: str | None = None) -> str:
    record = {
        "event": "feedback",
        "answer_request_id": answer_request_id,
        "rating": rating,
        "reported": reported,
        "comment": comment,
    }
    return json.dumps(record, ensure_ascii=False)


def test_log_lines_with_a_prefix_are_read_and_other_lines_ignored():
    lines = [
        f"ai-engine-1  | {query('a', 'Bonjour')}",
        "INFO:     Uvicorn running on http://0.0.0.0:8000",
        "{pas du json",
        '{"sans": "event"}',
    ]

    assert [event["request_id"] for event in read_events(lines)] == ["a"]


def test_unanswered_and_badly_rated_questions_become_candidates_once():
    events = read_events(
        [
            query("a", "Quel GPS acheter ?", "off_topic"),
            query("b", "Combien coûte la visite technique ?"),
            query("c", "Combien coûte la visite technique ?"),
            query("d", "Quel âge pour le permis B ?"),
            query("e", "quel gps acheter ?", "not_found"),
            feedback("b", "down", comment="Le prix est faux"),
            feedback("c", None, reported=True),
            feedback("d", "up"),
        ]
    )

    candidates = find_candidates(events)

    assert [c["question"] for c in candidates] == ["Quel GPS acheter ?", "Combien coûte la visite technique ?"]
    assert all(c["expected"] is None for c in candidates)  # à annoter par la personne qui relit
    assert candidates[1]["reasons"] == ["avis négatif", "signalée"]
    assert candidates[1]["comments"] == ["Le prix est faux"]


def test_feedback_without_its_question_in_the_logs_is_skipped():
    assert find_candidates(read_events([feedback("inconnu", "down")])) == []


def test_log_lines_are_read_in_utf8_or_in_the_windows_console_encoding():
    assert decode_line("périmé".encode()) == "périmé"
    assert decode_line("périmé".encode("cp1252")) == "périmé"
