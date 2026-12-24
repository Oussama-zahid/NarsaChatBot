"""Sélection du modèle (evaluation/select_model.py) : F1, règles de refus et fichier de réglages."""

import pytest

from config import Settings
from evaluation.evaluate import QuestionResult, answer_f1
from evaluation.select_model import CANDIDATES, MIN_F1, model_file, rejection_reasons


def result(expected: list[str], cited: list[str]) -> QuestionResult:
    return QuestionResult(
        expected=expected,
        rank=None,
        relevant_in_top_k=0,
        ndcg=0.0,
        best_score=0.9,
        cited_documents=cited,
        context_precision=None,
        facts=0,
        facts_in_context=0,
        facts_in_answer=0,
        fragments=0,
        unsupported=[],
        legal_references=0,
        legal_references_found=0,
        words=0,
        latency_ms=1.0,
        error=None,
        in_vocabulary=True,
    )


RIGHT = result(["P1"], ["P1", "P2"])
WRONG_FICHE_FIRST = result(["P1"], ["P2", "P1"])
WRONGLY_REFUSED = result(["P1"], [])
RIGHTLY_REFUSED = result([], [])
ANSWERED_OFF_TOPIC = result([], ["P1"])


@pytest.mark.parametrize(
    ("results", "expected"),
    [
        ([RIGHT, RIGHTLY_REFUSED], 1.0),
        ([RIGHT, WRONG_FICHE_FIRST], 0.5),
        # 1 bonne réponse, 1 réponse donnée, 2 questions du domaine : précision 1, rappel 1/2
        ([RIGHT, WRONGLY_REFUSED], pytest.approx(2 / 3)),
        # 1 bonne réponse, 2 réponses données, 1 question du domaine : précision 1/2, rappel 1
        ([RIGHT, ANSWERED_OFF_TOPIC], pytest.approx(2 / 3)),
        ([RIGHTLY_REFUSED], 0.0),
    ],
    ids=["parfait", "mauvaise-fiche", "refus-a-tort", "hors-sujet-accepte", "aucune-question-du-domaine"],
)
def test_answer_f1(results, expected):
    assert answer_f1(results) == expected


def test_good_model_is_accepted():
    metrics = {"answer_f1": MIN_F1["dev"], "hallucinated_answers": 0, "errors": 0}

    assert rejection_reasons("dev", metrics) == []


def test_each_failure_is_a_reason_to_reject():
    metrics = {"answer_f1": MIN_F1["test2"] - 0.01, "hallucinated_answers": 1, "errors": 2}

    assert len(rejection_reasons("test2", metrics)) == 3


def test_selected_model_is_read_back_by_the_configuration(tmp_path):
    embedding, thresholds = CANDIDATES["MiniLM"]
    chosen = Settings(_env_file=None, **embedding, rag_min_score=thresholds[-1])
    path = tmp_path / "model.env"
    path.write_text(model_file(chosen, "essai"), encoding="utf-8")

    loaded = Settings(_env_file=path)

    assert loaded == chosen.model_copy(update={"embeddings_dir": loaded.embeddings_dir})
    assert loaded.embeddings_dir.name == "selected"


def test_prefix_keeps_its_final_space(tmp_path):
    path = tmp_path / "model.env"
    path.write_text(model_file(Settings(_env_file=None), "essai"), encoding="utf-8")

    assert Settings(_env_file=path).embedding_query_prefix == "query: "
