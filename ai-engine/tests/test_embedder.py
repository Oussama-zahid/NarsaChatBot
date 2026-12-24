"""Vrai modèle d'embeddings : exécuté seulement s'il est déjà téléchargé dans models/.

Ces tests ne téléchargent rien : en CI ou sur une machine neuve, ils sont ignorés (sauf le dernier).
Pour les lancer : démarrer une fois l'AI Engine (ou `python -m rag.engine`), puis pytest.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

import numpy as np
import pytest

from config import get_settings
from rag.embedder import OnnxEmbedder, create_embedder

settings = get_settings()
MODEL_DIR = settings.models_dir / settings.embedding_model.split("/")[-1]


@pytest.fixture(scope="module")
def embedder():
    if not (MODEL_DIR / settings.embedding_model_file).is_file():
        pytest.skip("modèle d'embeddings non téléchargé")
    return create_embedder(settings)


def test_vectors_are_normalized_with_384_dimensions(embedder):
    vectors = embedder.embed_passages(["Comment renouveler mon permis ?", "Visite technique"])

    assert vectors.shape == (2, 384)
    np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1.0, rtol=1e-5)
    assert embedder.embed_query("Visite technique").shape == (384,)


def test_question_is_closer_to_the_passage_that_answers_it_in_any_language(embedder):
    renewal, couscous = embedder.embed_passages(
        [
            "Renouvellement du permis. Le permis de conduire est valable 10 ans ; "
            "son renouvellement se demande en ligne sur E-ROKHSATI.",
            "Recette du couscous. Faire cuire la semoule à la vapeur avec les légumes.",
        ]
    )

    for question in ("Comment renouveler mon permis de conduire ?", "كيف أجدد رخصة السياقة؟"):
        query = embedder.embed_query(question)
        # Les similarités e5 sont tassées (≈ 0,7 à 0,95) : on compare, on ne fixe pas de valeur absolue
        assert query @ renewal > query @ couscous + 0.05


def test_long_texts_are_truncated_instead_of_failing(embedder):
    assert embedder.embed_passages(["mot " * (settings.embedding_max_tokens * 3)]).shape == (1, 384)
    assert embedder.embed_passages([]).shape[0] == 0


def test_a_passage_gets_the_same_vector_alone_or_with_others(embedder):
    texts = [
        "Visite technique annuelle des voitures de plus de cinq ans.",
        "Le permis de conduire est valable 10 ans ; son renouvellement se demande en ligne sur E-ROKHSATI.",
        "Amende de 2e classe.",
    ]

    together = embedder.embed_passages(texts)
    alone = np.vstack([embedder.embed_passages([text]) for text in texts])

    # Ajouter une fiche à la base ne doit pas changer les vecteurs des autres
    np.testing.assert_allclose(together, alone, atol=1e-6)


def test_vectors_do_not_depend_on_the_processor(monkeypatch, tmp_path):
    """Sans cette option, les scores changent sur un processeur sans VNNI (constaté dans la CI)."""
    session = MagicMock()
    session.return_value.get_outputs.return_value = [SimpleNamespace(name="last_hidden_state")]
    monkeypatch.setattr("rag.embedder.ort.InferenceSession", session)
    for name in ("Tokenizer", "Padding", "Truncation"):
        monkeypatch.setattr(f"rag.embedder.{name}", MagicMock())

    OnnxEmbedder(tmp_path, "modele.onnx", "essai")

    options = session.call_args.kwargs["sess_options"]
    assert options.get_session_config_entry("session.x64quantprecision") == "1"
