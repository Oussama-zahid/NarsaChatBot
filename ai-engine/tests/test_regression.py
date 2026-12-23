"""Non-régression de la recherche sur la vraie base, avec le vrai modèle d'embeddings.

Exécutés seulement si le modèle est déjà téléchargé dans models/, comme tests/test_embedder.py :
en CI ou sur une machine neuve, ils sont ignorés. Chaque cas vérifie les documents retrouvés
ET la réponse renvoyée en mode extractif (ce que voit l'utilisateur sans clé Claude).
"""

import pytest

from config import get_settings
from nlp.intent import analyze_question
from rag.engine import RagEngine, create_engine
from rag.ranking import matches_intent

settings = get_settings()
MODEL_DIR = settings.models_dir / settings.embedding_model.split("/")[-1]

pytestmark = pytest.mark.skipif(
    not (MODEL_DIR / settings.embedding_model_file).is_file(), reason="modèle d'embeddings non téléchargé"
)

# Question → fiche attendue en tête, fiches acceptées dans la réponse, phrases que la réponse doit contenir
CASES = {
    "Quelle est la distance de sécurité sur autoroute ?": (
        "R11",
        {"R11", "R2"},
        ["distance de sécurité suffisante", "aucune distance en mètres pour une voiture ordinaire"],
    ),
    "Quelle est la vitesse maximale sur autoroute ?": ("R2", {"R2", "R6"}, ["**120 km/h sur autoroute**"]),
    "Quelle est la sanction pour utilisation du téléphone au volant ?": (
        "R3",
        {"R3", "R2", "R4", "G7"},
        ["**téléphone tenu en main**", "**500 à 1 000 DH** (2e)"],
    ),
    "Que faire en cas d'accident avec blessés ?": (
        "R10",
        {"R10"},
        ["**alerter les secours**", "ne pas déplacer un blessé"],
    ),
    "Quelle est la différence entre une contravention et un délit ?": (
        "R3",
        {"R3", "R6"},
        ["jugés par le tribunal", "trois classes de **contraventions**"],
    ),
    "Est-il obligatoire de porter la ceinture de sécurité ?": (
        "R2",
        {"R2", "R3", "G7"},
        ["à l'avant et à l'arrière hors agglomération"],
    ),
    "Quelle est la signification d'un panneau STOP ?": (
        "R12",
        {"R12"},
        ["**marquer un temps d'arrêt**", "**céder le passage**"],
    ),
    # Darija en lettres latines : « Est-ce que le téléphone en main en voiture est interdit ? »
    "Wach téléphone f yeddi f tomobil mamnou3 ?": ("R2", {"R2", "R3", "G7"}, ["**tenir en main**"]),
}
# Questions dont la réponse n'est pas dans la base : le chatbot doit le dire, sans source
ABSENT = [
    "Donne-moi une information qui ne figure pas dans ta base documentaire.",
    "Quelle est la recette du couscous ?",
]


@pytest.fixture(scope="module")
def engine(tmp_path_factory) -> RagEngine:
    # Index construit à part, sans toucher à embeddings/ ; jamais d'appel à Claude
    isolated = settings.model_copy(
        update={"embeddings_dir": tmp_path_factory.mktemp("embeddings"), "llm_api_key": None}
    )
    return create_engine(isolated)


@pytest.mark.parametrize("question", CASES)
def test_retrieved_documents_match_the_intent_of_the_question(engine: RagEngine, question: str):
    expected, _, _ = CASES[question]

    results = engine.retrieve(question, 5)

    assert results[0].passage.document_id == expected
    # Le passage classé premier traite du sujet de la question, pas seulement du même domaine
    assert matches_intent(analyze_question(question), results[0].passage.themes)


@pytest.mark.parametrize("question", CASES)
def test_answer_cites_only_passages_that_answer_the_question(engine: RagEngine, question: str):
    expected, accepted, phrases = CASES[question]
    intent = analyze_question(question)

    result = engine.answer(question)

    assert result.sources[0].passage.document_id == expected
    assert {source.passage.document_id for source in result.sources} <= accepted
    assert all(matches_intent(intent, s.passage.themes, aspect_suffices=True) for s in result.sources)
    for phrase in phrases:
        assert phrase in result.answer


@pytest.mark.parametrize("question", ABSENT)
def test_questions_outside_the_base_get_no_answer_and_no_source(engine: RagEngine, question: str):
    result = engine.answer(question)

    assert result.sources == []
    assert "aucune information fiable" in result.answer
    assert result.trace.outcome in ("off_topic", "not_found")
