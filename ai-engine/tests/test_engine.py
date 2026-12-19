"""Index de recherche et moteur RAG, avec le faux modèle d'embeddings."""

import json
from pathlib import Path

import numpy as np

from config import Settings
from nlp.chunking import Passage
from rag.answer import RetrievedPassage, compose_extractive_answer, select_cited_passages
from rag.engine import RagEngine, build_search_query, create_engine, load_or_build_index
from rag.generator import GeneratedAnswer
from rag.index import VectorIndex, compute_fingerprint
from rag.knowledge import load_documents
from tests.conftest import FakeEmbedder, FakeGenerator


def test_relevant_question_returns_cited_passages(engine: RagEngine):
    result = engine.answer("Combien coûte la visite technique ?", top_k=3)

    assert result.language == "fr"
    assert result.sources[0].passage.document_id == "T1"
    assert result.sources == sorted(result.sources, key=lambda s: s.score, reverse=True)
    assert all(s.score >= engine.min_score for s in result.sources)
    assert "**Fiche T1 — Visite technique des voitures**" in result.answer
    assert "khadamatnarsa.ma" in result.answer
    assert result.confidence == round(result.sources[0].score, 2)


def test_sources_are_the_cited_passages_shown_in_reading_order():
    def retrieved(document_id: str, position: int, score: float) -> RetrievedPassage:
        passage = Passage(
            id=f"{document_id}-{position}",
            position=position,
            document_id=document_id,
            document_label=f"Fiche {document_id}",
            titre="Titre",
            section="Frais",
            text=f"passage {document_id}-{position}",
            url=None,
        )
        return RetrievedPassage(passage, score)

    ranked = [retrieved("A", 3, 0.9), retrieved("A", 1, 0.8), retrieved("A", 2, 0.7)]
    ranked += [retrieved(doc, 1, 0.6 - i / 10) for i, doc in enumerate("BCD")]

    cited = select_cited_passages(ranked)
    answer = compose_extractive_answer(cited, "fr")

    # 2 passages au plus par document, 3 documents au plus : D n'est pas cité
    assert [item.passage.id for item in cited] == ["A-3", "A-1", "B-1", "C-1"]
    # Dans la réponse, les passages d'un même document suivent l'ordre de la fiche
    assert answer.index("passage A-1") < answer.index("passage A-3")
    assert "passage D-1" not in answer


def test_unrelated_question_returns_no_source(engine: RagEngine):
    result = engine.answer("Recette du couscous aux légumes")

    assert result.sources == []
    assert "aucune information fiable" in result.answer
    assert result.confidence < engine.min_score


def test_greeting_gets_a_presentation_without_searching(engine: RagEngine):
    result = engine.answer("Bonjour !")

    assert result.sources == []
    assert "assistant NARSA" in result.answer
    assert result.confidence is None
    assert engine.answer("السلام عليكم").answer.startswith("مرحبا")


def test_answer_language_follows_the_question_or_the_request(engine: RagEngine):
    assert engine.answer("كيف أجدد رخصة السياقة؟").language == "ar"
    # Le faux modèle ne relie pas l'anglais au français : la réponse est « rien trouvé », en anglais
    assert engine.answer("How much is the technical inspection?").answer.startswith("I found no")
    english = engine.answer("visite technique", language="en")
    assert english.language == "en"
    assert english.answer.startswith("Here are")


def test_short_follow_up_is_completed_with_the_previous_question():
    previous = ["Combien coûte la visite technique ?"]
    expected = "Combien coûte la visite technique ? Et pour une moto ?"

    assert build_search_query("Et pour une moto ?", previous) == expected
    assert build_search_query("Une question assez longue pour se suffire à elle-même ?", previous).startswith("Une")
    assert build_search_query("Et pour une moto ?", []) == "Et pour une moto ?"
    # La question courante répétée dans l'historique n'est pas ajoutée une seconde fois
    assert build_search_query("Et pour une moto ?", ["Et pour une moto ?"]) == "Et pour une moto ?"


def test_index_is_saved_then_reused_while_the_knowledge_is_unchanged(settings: Settings):
    embedder = FakeEmbedder()
    first = load_or_build_index(settings, embedder)
    calls_after_build = embedder.calls

    second = load_or_build_index(settings, embedder)

    assert calls_after_build == 1
    assert embedder.calls == calls_after_build  # rechargé depuis embeddings/, rien recalculé
    assert [p.id for p in second.passages] == [p.id for p in first.passages]
    np.testing.assert_allclose(second.vectors, first.vectors)


def test_index_is_rebuilt_when_a_fiche_changes(settings: Settings, knowledge_dir: Path):
    embedder = FakeEmbedder()
    load_or_build_index(settings, embedder)
    fiche = knowledge_dir / "immatriculation" / "T2-duplicata.md"
    fiche.write_text(fiche.read_text(encoding="utf-8") + "\n**Frais.** 400 DH.\n", encoding="utf-8")

    index = load_or_build_index(settings, embedder)

    assert embedder.calls == 2
    assert any(p.section == "Frais" and p.document_id == "T2" for p in index.passages)


def test_fingerprint_depends_on_model_and_chunk_size(knowledge_dir: Path):
    documents = load_documents(knowledge_dir)
    reference = compute_fingerprint(documents, "modele-a", 50)

    assert compute_fingerprint(documents, "modele-a", 50) == reference
    assert compute_fingerprint(documents, "modele-b", 50) != reference
    assert compute_fingerprint(documents, "modele-a", 40) != reference


def test_corrupted_or_missing_index_is_ignored(tmp_path: Path):
    assert VectorIndex.load(tmp_path, "empreinte") is None
    (tmp_path / "index.json").write_text("{pas du json", encoding="utf-8")
    assert VectorIndex.load(tmp_path, "empreinte") is None
    (tmp_path / "index.json").write_text(json.dumps({"fingerprint": "autre"}), encoding="utf-8")
    assert VectorIndex.load(tmp_path, "empreinte") is None


def test_search_on_an_empty_index_returns_nothing():
    assert VectorIndex([], np.zeros((0, 4), dtype=np.float32), "vide").search(np.ones(4), 5) == []


def test_question_without_domain_vocabulary_is_off_topic(settings: Settings, engine: RagEngine):
    # Mots communs avec la fiche T2 (perte, vol, agence), mais aucun mot du domaine
    question = "Que faire en cas de perte ou de vol de mon passeport à l'agence ?"
    unfiltered = create_engine(settings.model_copy(update={"rag_domain_filter": False}), FakeEmbedder())

    assert unfiltered.answer(question).sources[0].passage.document_id == "T2"
    result = engine.answer(question)
    assert result.sources == []
    assert "aucune information fiable" in result.answer
    assert result.confidence == unfiltered.answer(question).confidence


def test_engine_uses_the_configured_minimum_score(settings: Settings):
    strict = create_engine(settings.model_copy(update={"rag_min_score": 0.99}), FakeEmbedder())

    assert strict.answer("Combien coûte la visite technique ?").sources == []


# --- Rédaction par Claude (faux générateur : aucun appel réseau) ---

BOTH_FICHES = "Visite technique des voitures ou duplicata de la carte grise ?"


def with_generator(engine: RagEngine, result: GeneratedAnswer | None) -> tuple[RagEngine, FakeGenerator]:
    generator = FakeGenerator(result)
    return RagEngine(engine.index, engine.embedder, engine.min_score, generator), generator


def test_generated_answer_cites_only_the_fiches_claude_used(engine: RagEngine):
    generative, generator = with_generator(
        engine, GeneratedAnswer(answered=True, answer=" La visite coûte 300 DH [T1]. ", used_documents=["T1"])
    )

    result = generative.answer(BOTH_FICHES)

    sent = {item.passage.document_id for item in generator.calls[0]["passages"]}
    assert sent == {"T1", "T2"}
    assert result.answer == "La visite coûte 300 DH [T1]."
    assert result.sources and {item.passage.document_id for item in result.sources} == {"T1"}
    # La confiance reste le score de la recherche, comme en mode extractif
    assert result.confidence == engine.answer(BOTH_FICHES).confidence
    assert generative.answer_mode == "generative"
    assert engine.answer_mode == "extractive"


def test_unknown_fiche_ids_keep_every_passage_sent(engine: RagEngine):
    generative, generator = with_generator(
        engine, GeneratedAnswer(answered=True, answer="Réponse [Z9].", used_documents=["Z9"])
    )

    result = generative.answer(BOTH_FICHES)

    assert result.sources == generator.calls[0]["passages"]


def test_passages_judged_off_topic_by_claude_give_the_not_found_answer(engine: RagEngine):
    generative, _ = with_generator(engine, GeneratedAnswer(answered=False, answer="", used_documents=[]))

    result = generative.answer("Combien coûte la visite technique ?")

    assert result.sources == []
    assert "aucune information fiable" in result.answer
    assert result.confidence is not None


def test_failed_generation_falls_back_to_the_extractive_answer(engine: RagEngine):
    generative, generator = with_generator(engine, None)

    result = generative.answer("Combien coûte la visite technique ?")

    assert len(generator.calls) == 1
    assert result == engine.answer("Combien coûte la visite technique ?")
    assert "**Fiche T1 — Visite technique des voitures**" in result.answer


def test_claude_is_called_only_when_passages_are_relevant(engine: RagEngine):
    generative, generator = with_generator(engine, None)

    generative.answer("Bonjour !")
    generative.answer("Recette du couscous aux légumes")

    assert generator.calls == []


def test_follow_up_and_language_are_passed_to_claude(engine: RagEngine):
    generative, generator = with_generator(engine, None)

    generative.answer("Et pour une moto ?", previous_questions=["Combien coûte la visite technique ?"], language="en")
    generative.answer("Combien coûte la visite technique ?")

    assert generator.calls[0]["previous"] == "Combien coûte la visite technique ?"
    assert generator.calls[0]["language"] == "en"
    assert generator.calls[1]["previous"] is None
