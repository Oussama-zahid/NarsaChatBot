"""Outils communs aux tests : faux modèle d'embeddings, faux Claude et petite base de fiches.

Les tests n'utilisent jamais le vrai modèle : ils restent rapides, déterministes et
ne téléchargent rien. La qualité de la recherche réelle est mesurée à part, par
evaluation/evaluate.py.
"""

import re
import unicodedata
import zlib
from collections.abc import Sequence
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from config import BASE_DIR, Settings
from main import create_app
from nlp.text import Language
from rag.answer import RetrievedPassage
from rag.embedder import normalize
from rag.engine import RagEngine, create_engine
from rag.generator import GeneratedAnswer

REAL_KNOWLEDGE_DIR = BASE_DIR / "knowledge"


class FakeEmbedder:
    """Sac de mots : deux textes partageant des mots ont des vecteurs proches."""

    id = "fake-bag-of-words"
    dimensions = 256

    def __init__(self) -> None:
        self.calls = 0

    def embed_query(self, text: str) -> np.ndarray:
        return self.embed_passages([text])[0]

    def embed_passages(self, texts: Sequence[str]) -> np.ndarray:
        self.calls += 1
        vectors = np.zeros((len(texts), self.dimensions), dtype=np.float32)
        for row, text in enumerate(texts):
            plain = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
            for word in re.findall(r"[a-z]{3,}", plain):
                # crc32 et non hash() : hash() change d'une exécution à l'autre
                vectors[row, zlib.crc32(word.encode()) % self.dimensions] += 1.0
        return normalize(vectors + 1e-6)


FICHE_VISITE = """---
id: "T1"
titre: "Visite technique des voitures"
domaine: "controle-technique"
type: "fiche"
consulte_le: "2026-12-17"
sources:
  - "https://example.org/visite"
---

# Fiche T1 — Visite technique des voitures

*Résumé.* La visite technique est obligatoire tous les ans pour les voitures de plus de cinq ans. **[Officiel]**

**Frais.** La visite technique coûte 300 DH ([Guide](https://example.org/tarifs)). **[Secondaire]**

**Exemple.** Karim, dont la voiture a six ans, la présente chaque année et paie 300 DH.

**Sources (consultées le 2026-12-17).** [Guide](https://example.org/tarifs)
"""

FICHE_CARTE_GRISE = """---
id: "T2"
titre: "Duplicata de la carte grise"
domaine: "immatriculation"
type: "fiche"
consulte_le: "2026-12-17"
sources:
  - "https://example.org/duplicata"
---

# Fiche T2 — Duplicata de la carte grise

*Résumé.* En cas de perte ou de vol de la carte grise, il faut demander un duplicata à l'agence. **[Officiel]**
"""


@pytest.fixture
def knowledge_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "knowledge"
    (directory / "controle-technique").mkdir(parents=True)
    (directory / "immatriculation").mkdir()
    (directory / "README.md").write_text("# Ignoré par le chargement\n", encoding="utf-8")
    (directory / "controle-technique" / "T1-visite.md").write_text(FICHE_VISITE, encoding="utf-8")
    (directory / "immatriculation" / "T2-duplicata.md").write_text(FICHE_CARTE_GRISE, encoding="utf-8")
    return directory


@pytest.fixture
def settings(knowledge_dir: Path, tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        knowledge_dir=knowledge_dir,
        embeddings_dir=tmp_path / "embeddings",
        models_dir=tmp_path / "models",
        rag_min_score=0.3,
        # Jamais d'appel à Claude dans les tests, même si une clé est définie sur la machine
        llm_api_key=None,
    )


class FakeGenerator:
    """Remplace Claude : renvoie une réponse fixée et enregistre chaque appel."""

    def __init__(self, result: GeneratedAnswer | None) -> None:
        self.result = result
        self.calls: list[dict] = []

    def generate(
        self,
        question: str,
        passages: Sequence[RetrievedPassage],
        language: Language,
        previous_question: str | None = None,
    ) -> GeneratedAnswer | None:
        self.calls.append(
            {"question": question, "passages": list(passages), "language": language, "previous": previous_question}
        )
        return self.result


@pytest.fixture
def embedder() -> FakeEmbedder:
    return FakeEmbedder()


@pytest.fixture
def engine(settings: Settings, embedder: FakeEmbedder) -> RagEngine:
    return create_engine(settings, embedder)


@pytest.fixture
def client(engine: RagEngine):
    with TestClient(create_app(lambda: engine)) as test_client:
        yield test_client
