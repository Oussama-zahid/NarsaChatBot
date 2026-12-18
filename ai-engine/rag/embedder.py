"""Calcul des embeddings : un texte devient un vecteur de 384 nombres, comparable par cosinus.

Le modèle paraphrase-multilingual-MiniLM-L12-v2 (sentence-transformers, licence Apache-2.0)
place au même endroit des phrases de même sens, qu'elles soient en français, en arabe
ou en anglais. On l'exécute au format ONNX avec onnxruntime, comme sentence-transformers :
  1. tokenisation avec le tokenizer du modèle, tronquée à 128 tokens ;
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

# Longueur d'entraînement du modèle (sentence_bert_config.json : max_seq_length)
MAX_TOKENS = 128
_BATCH_SIZE = 32


class Embedder(Protocol):
    """Ce dont l'index a besoin : les tests le remplacent par un faux, sans modèle."""

    id: str  # identifie le modèle : entre dans l'empreinte de l'index

    def embed(self, texts: Sequence[str]) -> np.ndarray: ...


def normalize(vectors: np.ndarray) -> np.ndarray:
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    return (vectors / np.clip(norms, 1e-12, None)).astype(np.float32)


class OnnxEmbedder:
    def __init__(self, model_dir: Path, model_file: str, model_id: str):
        self.id = model_id
        self._tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json")).compile()
        pad_token = "<pad>"
        self._padding = Padding(pad_id=self._tokenizer.token_to_id(pad_token), pad_token=pad_token)
        self._truncation = Truncation(max_length=MAX_TOKENS)
        self._session = ort.InferenceSession(str(model_dir / model_file), providers=["CPUExecutionProvider"])
        self._input_names = {node.name for node in self._session.get_inputs()}
        outputs = [node.name for node in self._session.get_outputs()]
        self._output = "last_hidden_state" if "last_hidden_state" in outputs else outputs[0]

    def embed(self, texts: Sequence[str]) -> np.ndarray:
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
    model_id = f"{settings.embedding_model}@{settings.embedding_model_revision[:12]}/{settings.embedding_model_file}"
    return OnnxEmbedder(model_dir, settings.embedding_model_file, model_id)
