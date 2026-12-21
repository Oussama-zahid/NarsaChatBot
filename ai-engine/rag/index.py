"""Index de recherche : un vecteur par passage, recherche par similarité cosinus.

L'index est un artefact régénérable (non versionné), enregistré dans embeddings/ :
- index.json  : les passages et l'empreinte des données qui ont servi à le construire ;
- vectors.npy : la matrice (nombre de passages × 384) des vecteurs normalisés.

L'empreinte change dès qu'une fiche, le modèle, le découpage ou les thèmes changent : l'index est
alors reconstruit au démarrage, sans action manuelle.
"""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

import numpy as np

from nlp.chunking import CHUNKER_VERSION, Passage
from nlp.intent import THEMES_VERSION
from rag.knowledge import Document

_INDEX_FILE = "index.json"
_VECTORS_FILE = "vectors.npy"


class VectorIndex:
    def __init__(self, passages: Sequence[Passage], vectors: np.ndarray, fingerprint: str):
        if len(passages) != len(vectors):
            raise ValueError(f"{len(passages)} passages pour {len(vectors)} vecteurs")
        self.passages = list(passages)
        self.vectors = vectors
        self.fingerprint = fingerprint

    def __len__(self) -> int:
        return len(self.passages)

    def similarities(self, query_vector: np.ndarray) -> np.ndarray:
        """Similarité cosinus de chaque passage avec la question (le classement est fait par le moteur)."""
        # Vecteurs normalisés : le produit scalaire est la similarité cosinus
        return self.vectors @ query_vector if self.passages else np.zeros(0)

    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        np.save(directory / _VECTORS_FILE, self.vectors)
        content = {"fingerprint": self.fingerprint, "passages": [asdict(passage) for passage in self.passages]}
        (directory / _INDEX_FILE).write_text(json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, directory: Path, fingerprint: str) -> "VectorIndex | None":
        """L'index enregistré, ou None s'il est absent, illisible ou périmé."""
        try:
            content = json.loads((directory / _INDEX_FILE).read_text(encoding="utf-8"))
            if content.get("fingerprint") != fingerprint:
                return None
            vectors = np.load(directory / _VECTORS_FILE)
            passages = [Passage(**{**item, "themes": tuple(item.get("themes", ()))}) for item in content["passages"]]
            return cls(passages, vectors, fingerprint)
        except (OSError, ValueError, KeyError, TypeError):
            return None


def compute_fingerprint(documents: Sequence[Document], embedder_id: str, max_words: int) -> str:
    """Résumé (SHA-256) de tout ce qui détermine le contenu de l'index."""
    digest = hashlib.sha256(f"{embedder_id}|chunker-{CHUNKER_VERSION}|themes-{THEMES_VERSION}|{max_words}".encode())
    for document in sorted(documents, key=lambda d: d.id):
        digest.update(json.dumps(asdict(document), ensure_ascii=False, sort_keys=True).encode())
    return digest.hexdigest()
