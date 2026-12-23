"""Chargement de la base de connaissances (knowledge/) : en-tête YAML + corps Markdown."""

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

_FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n(.*)\Z", re.DOTALL)
_REQUIRED_FIELDS = ("id", "titre", "domaine", "type")


class KnowledgeError(ValueError):
    """La base de connaissances est absente ou mal formée."""


@dataclass(frozen=True)
class Document:
    id: str
    titre: str
    domaine: str
    type: str  # fiche | presentation | registre
    consulte_le: str
    sources: tuple[str, ...]
    body: str
    # Facultatifs : titre traduit, indexé pour les questions en arabe et en anglais
    titre_ar: str = ""
    titre_en: str = ""
    # Facultatif : Résumé de la fiche en arabe, indexé avec le Résumé et affiché en tête d'une
    # réponse en arabe (traduction non officielle : chiffres et articles repris de la fiche)
    resume_ar: str = ""

    @property
    def label(self) -> str:
        """Nom affiché comme source dans les réponses."""
        if self.type == "fiche":
            return f"Fiche {self.id} — {self.titre}"
        if self.type == "presentation":
            return f"Présentation — {self.titre}"
        return self.titre


def load_documents(knowledge_dir: Path) -> list[Document]:
    """Lit tous les .md du dossier (sauf README.md), dans un ordre stable."""
    if not knowledge_dir.is_dir():
        raise KnowledgeError(f"Dossier de la base de connaissances introuvable : {knowledge_dir}")
    documents = [_read(path) for path in sorted(knowledge_dir.rglob("*.md")) if path.name != "README.md"]
    if not documents:
        raise KnowledgeError(f"Aucune fiche dans {knowledge_dir}")
    seen: set[str] = set()
    for document in documents:
        if document.id in seen:
            raise KnowledgeError(f"Identifiant en double dans la base de connaissances : {document.id}")
        seen.add(document.id)
    return documents


def _read(path: Path) -> Document:
    # read_text convertit les fins de ligne Windows (\r\n) en \n
    match = _FRONT_MATTER.match(path.read_text(encoding="utf-8"))
    if not match:
        raise KnowledgeError(f"En-tête YAML absent ou mal fermé : {path}")
    meta = yaml.safe_load(match.group(1)) or {}
    missing = [field for field in _REQUIRED_FIELDS if not meta.get(field)]
    if missing:
        raise KnowledgeError(f"Champ(s) manquant(s) {missing} dans l'en-tête de {path}")
    return Document(
        id=str(meta["id"]),
        titre=str(meta["titre"]),
        domaine=str(meta["domaine"]),
        type=str(meta["type"]),
        # Une date écrite sans guillemets est lue par YAML comme une date : on la remet en texte
        consulte_le=str(meta.get("consulte_le", "")),
        sources=tuple(str(url) for url in meta.get("sources") or ()),
        body=match.group(2),
        titre_ar=str(meta.get("titre_ar") or ""),
        titre_en=str(meta.get("titre_en") or ""),
        resume_ar=str(meta.get("resume_ar") or ""),
    )
