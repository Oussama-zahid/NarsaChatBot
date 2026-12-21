"""Chargement de la base de connaissances : la vraie (knowledge/) et des cas d'erreur."""

from pathlib import Path

import pytest

from rag.knowledge import KnowledgeError, load_documents
from tests.conftest import FICHE_VISITE, REAL_KNOWLEDGE_DIR


def test_real_knowledge_base_loads_with_unique_ids():
    documents = load_documents(REAL_KNOWLEDGE_DIR)
    fiches = [d for d in documents if d.type == "fiche"]

    assert len(fiches) == 54
    assert len([d for d in documents if d.type == "presentation"]) == 6
    assert len({d.id for d in documents}) == len(documents)
    # Recherche initiale le 17/12 ; fiches R10 (accident) et R11 (distances) ajoutées le 20/12
    assert all(d.sources and d.consulte_le in ("2026-12-17", "2026-12-20") for d in fiches)
    # Titres traduits (arabe, anglais) présents partout : ils aident la recherche multilingue
    assert all(d.titre_ar and d.titre_en for d in documents)
    # Résumé en arabe dans chaque fiche : réponse directe à une question en arabe
    assert all(d.resume_ar for d in fiches)


def test_labels_depend_on_document_type():
    documents = {d.id: d for d in load_documents(REAL_KNOWLEDGE_DIR)}

    assert documents["G1"].label.startswith("Fiche G1 — Renouvellement du permis")
    assert documents["presentation-narsa"].label.startswith("Présentation — ")


def test_readme_is_ignored(knowledge_dir: Path):
    assert {d.id for d in load_documents(knowledge_dir)} == {"T1", "T2"}


def test_translated_titles_are_optional(knowledge_dir: Path):
    assert all(d.titre_ar == "" and d.titre_en == "" for d in load_documents(knowledge_dir))


def test_missing_directory_is_reported(tmp_path: Path):
    with pytest.raises(KnowledgeError, match="introuvable"):
        load_documents(tmp_path / "absent")


def test_missing_front_matter_is_reported(tmp_path: Path):
    (tmp_path / "sans-entete.md").write_text("# Pas d'en-tête\n", encoding="utf-8")
    with pytest.raises(KnowledgeError, match="En-tête YAML"):
        load_documents(tmp_path)


def test_missing_required_field_is_reported(tmp_path: Path):
    without_title = FICHE_VISITE.replace('titre: "Visite technique des voitures"\n', "")
    (tmp_path / "incomplet.md").write_text(without_title, encoding="utf-8")
    with pytest.raises(KnowledgeError, match="titre"):
        load_documents(tmp_path)


def test_duplicate_ids_are_reported(tmp_path: Path):
    (tmp_path / "a.md").write_text(FICHE_VISITE, encoding="utf-8")
    (tmp_path / "b.md").write_text(FICHE_VISITE, encoding="utf-8")
    with pytest.raises(KnowledgeError, match="double"):
        load_documents(tmp_path)
