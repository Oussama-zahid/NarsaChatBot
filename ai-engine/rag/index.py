"""Index de recherche : un vecteur par passage dans FAISS, recherche par similarité cosinus.

`IndexFlatIP` compare la question à tous les passages (recherche exacte, sans approximation) : pour
quelques centaines de passages, c'est immédiat, et aucun bon passage ne peut être manqué. Les index
approchés de FAISS (IVF, HNSW) ne se justifient qu'à partir de dizaines de milliers de passages.

L'index est un artefact régénérable (non versionné), enregistré dans embeddings/ :
- index.json  : les passages et l'empreinte des données qui ont servi à le construire ;
- index.faiss : l'index FAISS des vecteurs normalisés (nombre de passages × 384).

L'empreinte change dès qu'une fiche, le modèle, le découpage ou les thèmes changent : l'index est
alors reconstruit au démarrage, sans action manuelle.
"""

import hashlib
import json
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path

import faiss
import numpy as np

from nlp.chunking import CHUNKER_VERSION, Passage
from nlp.intent import THEMES_VERSION
from rag.knowledge import Document

_INDEX_FILE = "index.json"
_VECTORS_FILE = "index.faiss"


class VectorIndex:
    def __init__(self, passages: Sequence[Passage], vectors: np.ndarray, fingerprint: str):
        if len(passages) != len(vectors):
            raise ValueError(f"{len(passages)} passages pour {len(vectors)} vecteurs")
        self.passages = list(passages)
        self.fingerprint = fingerprint
        # Vecteurs normalisés : le produit scalaire (Inner Product) est la similarité cosinus
        self._faiss = faiss.IndexFlatIP(max(vectors.shape[1], 1))
        if self.passages:
            self._faiss.add(np.ascontiguousarray(vectors, dtype=np.float32))

    def __len__(self) -> int:
        return len(self.passages)

    @property
    def vectors(self) -> np.ndarray:
        """Les vecteurs enregistrés dans l'index, un par passage."""
        return self._faiss.reconstruct_n(0, len(self))

    def similarities(self, query_vector: np.ndarray) -> np.ndarray:
        """Similarité cosinus de chaque passage avec la question, dans l'ordre des passages.

        FAISS renvoie les passages du plus proche au plus éloigné ; on les remet dans l'ordre de
        l'index, car le moteur a besoin de tous les scores : il ajoute le bonus de thème avant de
        classer (rag/ranking.py).
        """
        if not self.passages:
            return np.zeros(0, dtype=np.float32)
        query = np.ascontiguousarray(query_vector, dtype=np.float32).reshape(1, -1)
        scores, rows = self._faiss.search(query, len(self))
        similarities = np.empty(len(self), dtype=np.float32)
        similarities[rows[0]] = scores[0]
        return similarities

    def save(self, directory: Path) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        # Écrit par Python, pas par faiss.write_index, qui échoue sous Windows si le chemin a un accent
        (directory / _VECTORS_FILE).write_bytes(faiss.serialize_index(self._faiss).tobytes())
        content = {"fingerprint": self.fingerprint, "passages": [asdict(passage) for passage in self.passages]}
        (directory / _INDEX_FILE).write_text(json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")

    @classmethod
    def load(cls, directory: Path, fingerprint: str) -> "VectorIndex | None":
        """L'index enregistré, ou None s'il est absent, illisible ou périmé."""
        try:
            content = json.loads((directory / _INDEX_FILE).read_text(encoding="utf-8"))
            if content.get("fingerprint") != fingerprint:
                return None
            stored = np.frombuffer((directory / _VECTORS_FILE).read_bytes(), dtype=np.uint8)
            vectors = faiss.deserialize_index(stored).reconstruct_n()
            passages = [Passage(**{**item, "themes": tuple(item.get("themes", ()))}) for item in content["passages"]]
            return cls(passages, vectors, fingerprint)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError):  # RuntimeError : fichier FAISS abîmé
            return None


def compute_fingerprint(documents: Sequence[Document], embedder_id: str, max_words: int) -> str:
    """Résumé (SHA-256) de tout ce qui détermine le contenu de l'index."""
    digest = hashlib.sha256(f"{embedder_id}|chunker-{CHUNKER_VERSION}|themes-{THEMES_VERSION}|{max_words}".encode())
    for document in sorted(documents, key=lambda d: d.id):
        digest.update(json.dumps(asdict(document), ensure_ascii=False, sort_keys=True).encode())
    return digest.hexdigest()
