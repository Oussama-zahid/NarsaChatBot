"""Calcul des embeddings : un texte devient un vecteur de 384 nombres, comparable par cosinus.

Le modèle multilingual-e5-small (intfloat, licence MIT) est entraîné à rapprocher une question
des passages qui y répondent, qu'ils soient en français, en arabe ou en anglais. Il demande
de préfixer les textes : « query: » pour une question, « passage: » pour un passage indexé.
On l'exécute au format ONNX avec onnxruntime :
  1. tokenisation avec le tokenizer du modèle, tronquée à 512 tokens ;
  2. passage dans le réseau : un vecteur par token ;
  3. moyenne des vecteurs des vrais tokens, sans le remplissage (mean pooling) ;
  4. normalisation : le produit scalaire de deux vecteurs devient leur similarité cosinus.
"""

from collections.abc import Sequence
from pathlib import Path
from typing import Protocol

import numpy as np
import onnxruntime as ort
from huggingface_hub import hf_hub_download
from tokenizers import Padding, Tokenizer, Truncation

from config import Settings

# Un texte à la fois. Le modèle quantifié calcule ses échelles sur tout le lot : un passage
# encodé avec d'autres reçoit un vecteur un peu différent (jusqu'à 0,006 de score), qui dépend
# de ses voisins. Seul, il reçoit toujours le même vecteur, comme la question : ajouter une fiche
# ne déplace plus les autres. Mesuré presque aussi rapide (7,7 s contre 7,1 s pour 423 passages).
_BATCH_SIZE = 1

# Les poids du modèle sont des entiers signés, prévus pour les processeurs à instructions VNNI. Sur les
# autres, le calcul rapide déborde : les scores changent (jusqu'à 0,02 mesuré), donc les réponses aussi.
# Or GitHub Actions et Azure prêtent des machines différentes. Cette option d'onnxruntime calcule
# alors sans débordement, un peu plus lentement ; elle ne change rien sur un processeur VNNI.
_EXACT_ON_ANY_CPU = ("session.x64quantprecision", "1")


class Embedder(Protocol):
    """Ce dont l'index a besoin : les tests le remplacent par un faux, sans modèle."""

    id: str  # identifie le modèle et sa configuration : entre dans l'empreinte de l'index

    def embed_query(self, text: str) -> np.ndarray: ...

    def embed_passages(self, texts: Sequence[str]) -> np.ndarray: ...


def normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return (vectors / np.clip(norms, 1e-12, None)).astype(np.float32)


class OnnxEmbedder:
    def __init__(
        self,
        model_dir: Path,
        model_file: str,
        model_id: str,
        *,
        query_prefix: str = "",
        passage_prefix: str = "",
        max_tokens: int = 512,
    ):
        self.id = model_id
        self._query_prefix = query_prefix
        self._passage_prefix = passage_prefix
        self._tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json")).compile()
        pad_token = "<pad>"
        self._padding = Padding(pad_id=self._tokenizer.token_to_id(pad_token), pad_token=pad_token)
        self._truncation = Truncation(max_length=max_tokens)
        options = ort.SessionOptions()
        options.add_session_config_entry(*_EXACT_ON_ANY_CPU)
        self._session = ort.InferenceSession(
            str(model_dir / model_file), sess_options=options, providers=["CPUExecutionProvider"]
        )
        self._input_names = {node.name for node in self._session.get_inputs()}
        outputs = [node.name for node in self._session.get_outputs()]
        self._output = "last_hidden_state" if "last_hidden_state" in outputs else outputs[0]

    def embed_query(self, text: str) -> np.ndarray:
        return self._embed([self._query_prefix + text])[0]

    def embed_passages(self, texts: Sequence[str]) -> np.ndarray:
        return self._embed([self._passage_prefix + text for text in texts])

    def _embed(self, texts: Sequence[str]) -> np.ndarray:
        batches = [self._embed_batch(texts[i : i + _BATCH_SIZE]) for i in range(0, len(texts), _BATCH_SIZE)]
        return normalize(np.vstack(batches)) if batches else np.zeros((0, 0), dtype=np.float32)

    def _embed_batch(self, texts: Sequence[str]) -> np.ndarray:
        encodings = self._tokenizer.encode_batch(list(texts), padding=self._padding, truncation=self._truncation)
        ids = np.array([encoding.ids for encoding in encodings], dtype=np.int64)
        mask = np.array([encoding.attention_mask for encoding in encodings], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": mask}
        if "token_type_ids" in self._input_names:
            feed["token_type_ids"] = np.zeros_like(ids)
        hidden = self._session.run([self._output], feed)[0]  # (textes, tokens, 384)
        summed = (hidden * mask[:, :, None]).sum(axis=1)
        return summed / np.clip(mask.sum(axis=1, keepdims=True), 1, None)


def create_embedder(settings: Settings) -> OnnxEmbedder:
    """Télécharge le modèle dans models/ s'il n'y est pas encore, puis le charge."""
    model_dir = settings.models_dir / settings.embedding_model.split("/")[-1]
    for filename in ("tokenizer.json", settings.embedding_model_file):
        # Déjà présent : aucun accès réseau (le conteneur Docker fonctionne hors ligne)
        if not (model_dir / filename).is_file():
            hf_hub_download(
                repo_id=settings.embedding_model,
                filename=filename,
                revision=settings.embedding_model_revision,
                local_dir=model_dir,
            )
    # Tout ce qui change les vecteurs : modèle, version, fichier, préfixes, longueur maximale, lot, calcul
    model_id = (
        f"{settings.embedding_model}@{settings.embedding_model_revision[:12]}/{settings.embedding_model_file}"
        f"|{settings.embedding_query_prefix!r}|{settings.embedding_passage_prefix!r}|{settings.embedding_max_tokens}"
        f"|lot-{_BATCH_SIZE}|calcul-exact"
    )
    return OnnxEmbedder(
        model_dir,
        settings.embedding_model_file,
        model_id,
        query_prefix=settings.embedding_query_prefix,
        passage_prefix=settings.embedding_passage_prefix,
        max_tokens=settings.embedding_max_tokens,
    )
