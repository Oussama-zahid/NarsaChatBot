"""Vrai modèle d'embeddings : exécuté seulement s'il est déjà téléchargé dans models/.

Ces tests ne téléchargent rien : en CI ou sur une machine neuve, ils sont ignorés.
Pour les lancer : démarrer une fois l'AI Engine (ou `python -m rag.engine`), puis pytest.
"""

import numpy as np
import pytest

from config import get_settings
from rag.embedder import MAX_TOKENS, create_embedder

settings = get_settings()
MODEL_DIR = settings.models_dir / settings.embedding_model.split("/")[-1]

pytestmark = pytest.mark.skipif(
    not (MODEL_DIR / settings.embedding_model_file).is_file(), reason="modèle d'embeddings non téléchargé"
)


@pytest.fixture(scope="module")
def embedder():
    return create_embedder(settings)


def test_vectors_are_normalized_with_384_dimensions(embedder):
    vectors = embedder.embed(["Comment renouveler mon permis ?", "Visite technique"])

    assert vectors.shape == (2, 384)
    np.testing.assert_allclose(np.linalg.norm(vectors, axis=1), 1.0, rtol=1e-5)


def test_same_question_in_french_and_arabic_are_close(embedder):
    french, arabic, unrelated = embedder.embed(
        ["Comment renouveler mon permis de conduire ?", "كيف أجدد رخصة السياقة؟", "Quelle est la recette du couscous ?"]
    )

    assert french @ arabic > 0.8
    assert french @ unrelated < 0.2


def test_long_texts_are_truncated_instead_of_failing(embedder):
    assert embedder.embed(["mot " * (MAX_TOKENS * 3)]).shape == (1, 384)
    assert embedder.embed([]).shape[0] == 0
