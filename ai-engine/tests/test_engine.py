"""Index de recherche et moteur RAG, avec le faux modèle d'embeddings."""

import json
from pathlib import Path

import numpy as np
import pytest

from config import Settings
from nlp.chunking import Passage
from nlp.intent import QueryIntent
from rag.advice import find_advice, load_advice
from rag.engine import RagEngine, build_search_query, create_engine, load_or_build_index
from rag.generator import GeneratedAnswer
from rag.index import VectorIndex, compute_fingerprint
from rag.knowledge import load_documents
from rag.ranking import W_THEME, matches_intent, relevance_scores
from tests.conftest import FakeEmbedder, FakeGenerator


def test_relevant_question_returns_cited_passages(engine: RagEngine):
    result = engine.answer("Combien coûte la visite technique ?", top_k=3)

    assert result.language == "fr"
    assert result.sources[0].passage.document_id == "T1"
    assert result.sources == sorted(result.sources, key=lambda s: s.score, reverse=True)
    assert all(s.score >= engine.min_score for s in result.sources)
    # La réponse commence par la fiche la plus proche, sans intitulé ; elle est nommée dans les sources
    assert result.answer.startswith("La visite technique est obligatoire")
    assert "- Fiche T1 — Visite technique des voitures" in result.answer
    assert "khadamatnarsa.ma" in result.answer
    assert result.confidence == round(result.sources[0].score, 2)


def test_cited_section_is_shown_as_written_in_the_fiche(engine: RagEngine):
    answer = engine.answer("Combien coûte la visite technique ?", top_k=3).answer

    # Gras, lien et étiquette de preuve gardés, au lieu du texte brut du passage
    frais = "**Frais.** La visite technique coûte 300 DH ([Guide](https://example.org/tarifs)). **[Secondaire]**"
    assert frais in answer
    # Le sens des étiquettes présentes est rappelé sous la réponse, et seulement celles-là
    assert "**[Secondaire]** presse ou guide privé" in answer
    assert "**[Annoncé]**" not in answer


def test_answer_shows_the_example_sources_and_glossary_of_the_fiche(settings: Settings, knowledge_dir: Path):
    (knowledge_dir / "glossaire.yml").write_text("- terme: DH\n  fr: dirham, la monnaie marocaine\n", encoding="utf-8")
    engine = create_engine(settings, FakeEmbedder())

    answer = engine.answer("Combien coûte la visite technique ?").answer

    # L'exemple est affiché, mais n'est pas indexé : ce n'est pas une source
    assert "**Exemple.** Karim" in answer
    assert all(passage.section != "Exemple" for passage in engine.index.passages)
    assert "(consultées le 17/12/2026) : [Guide](https://example.org/tarifs)" in answer
    assert "**Lexique**\n\n- **DH** : dirham, la monnaie marocaine" in answer


def test_closest_fiche_starts_with_its_summary_even_when_it_was_not_retrieved():
    texts = {"Résumé": "résumé général démarche", "Frais": "frais tarif prix montant", "Étapes": "étapes tarif prix"}
    passages = [
        Passage(f"A-{i}", i, "A", "Fiche A", "Titre", section, text, None)
        for i, (section, text) in enumerate(texts.items(), 1)
    ]
    embedder = FakeEmbedder()
    engine = RagEngine(VectorIndex(passages, embedder.embed_passages(list(texts.values())), "test"), embedder, 0.3)

    result = engine.answer("Quel tarif pour le permis : prix et montant ?")

    # Le Résumé, sans mot commun avec la question, est ajouté avec son vrai score (presque nul)
    assert [source.passage.id for source in result.sources] == ["A-2", "A-3", "A-1"]
    assert result.sources[-1].score < engine.min_score
    answer = result.answer
    assert answer.index("résumé général") < answer.index("**Frais.**") < answer.index("**Étapes.**")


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
    # Les fiches sont en français : la réponse l'annonce dans la langue de la question
    assert english.answer.startswith("*Here is what the NARSA knowledge base says")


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


def test_fingerprint_depends_on_model_chunk_size_and_theme_rules(knowledge_dir: Path, monkeypatch):
    documents = load_documents(knowledge_dir)
    reference = compute_fingerprint(documents, "modele-a", 50)

    assert compute_fingerprint(documents, "modele-a", 50) == reference
    assert compute_fingerprint(documents, "modele-b", 50) != reference
    assert compute_fingerprint(documents, "modele-a", 40) != reference
    # Les thèmes des passages sont enregistrés dans l'index : nouvelles règles, nouvel index
    monkeypatch.setattr("rag.index.THEMES_VERSION", "autres-regles")
    assert compute_fingerprint(documents, "modele-a", 50) != reference


def test_passage_themes_are_saved_with_the_index(settings: Settings, knowledge_dir: Path):
    fiche = knowledge_dir / "controle-technique" / "T1-visite.md"
    fiche.write_text(fiche.read_text(encoding="utf-8") + "\n**Sanction.** Amende de 700 DH.\n", encoding="utf-8")
    load_or_build_index(settings, FakeEmbedder())

    reloaded = load_or_build_index(settings, FakeEmbedder())

    assert [p.themes for p in reloaded.passages if p.section == "Sanction"] == [("sanctions",)]


def test_corrupted_or_missing_index_is_ignored(tmp_path: Path):
    assert VectorIndex.load(tmp_path, "empreinte") is None
    (tmp_path / "index.json").write_text("{pas du json", encoding="utf-8")
    assert VectorIndex.load(tmp_path, "empreinte") is None
    (tmp_path / "index.json").write_text(json.dumps({"fingerprint": "autre"}), encoding="utf-8")
    assert VectorIndex.load(tmp_path, "empreinte") is None


def test_damaged_vector_file_means_a_rebuilt_index(settings: Settings):
    embedder = FakeEmbedder()
    load_or_build_index(settings, embedder)
    vectors = settings.embeddings_dir / "index.faiss"
    vectors.write_bytes(vectors.read_bytes()[:20])

    index = load_or_build_index(settings, embedder)

    assert embedder.calls == 2  # fichier coupé : l'index est reconstruit au lieu d'arrêter le service
    assert len(index) > 0


def test_faiss_similarities_are_the_exact_cosines_in_passage_order(settings: Settings):
    embedder = FakeEmbedder()
    index = load_or_build_index(settings, embedder)
    query = embedder.embed_query("Combien coûte la visite technique ?")

    np.testing.assert_allclose(index.similarities(query), index.vectors @ query, atol=1e-6)


def test_similarities_of_an_empty_index_are_empty():
    assert len(VectorIndex([], np.zeros((0, 4), dtype=np.float32), "vide").similarities(np.ones(4))) == 0


def test_question_without_domain_vocabulary_is_off_topic(settings: Settings, engine: RagEngine):
    # Mots communs avec la fiche T2 (perte, vol, agence), mais aucun mot du domaine
    question = "Que faire en cas de perte ou de vol de mon passeport à l'agence ?"
    unfiltered = create_engine(settings.model_copy(update={"rag_domain_filter": False}), FakeEmbedder())

    assert unfiltered.answer(question).sources[0].passage.document_id == "T2"
    result = engine.answer(question)
    assert result.sources == []
    assert "aucune information fiable" in result.answer
    assert result.confidence == unfiltered.answer(question).confidence


def test_purchase_advice_is_off_topic_even_with_a_road_word(engine: RagEngine):
    # « siège auto » est un sujet de la route, mais choisir un produit n'est pas une démarche
    result = engine.answer("Quel siège auto choisir pour un bébé ?")

    assert result.sources == []
    assert result.trace.outcome == "off_topic"


def test_an_arabic_summary_finds_the_fiche_and_cites_its_french_section_on_the_subject(
    settings: Settings, tmp_path: Path
):
    directory = tmp_path / "knowledge-ar" / "code-de-la-route"
    directory.mkdir(parents=True)
    (directory / "T3-regles.md").write_text(
        """---
id: "T3"
titre: "Règles de conduite"
domaine: "code-de-la-route"
type: "fiche"
resume_ar: "حزام السلامة إجباري. السرعة محدودة."
---

*Résumé.* Les vitesses sont limitées.

**Ceinture.** La ceinture est obligatoire à l'avant.
""",
        encoding="utf-8",
    )
    arabic = create_engine(
        settings.model_copy(update={"knowledge_dir": directory.parent, "embeddings_dir": tmp_path / "e"}),
        FakeEmbedder(),
    )

    results = arabic.retrieve("حزام السلامة إجباري", 3)

    assert results[0].passage.section == "Ceinture"
    assert not any(item.passage.translated_summary for item in results)


def test_engine_uses_the_configured_minimum_score(settings: Settings):
    strict = create_engine(settings.model_copy(update={"rag_min_score": 0.99}), FakeEmbedder())

    assert strict.answer("Combien coûte la visite technique ?").sources == []


# --- Rédaction par Claude (faux générateur : aucun appel réseau) ---

# Les deux fiches à moins de 0,025 l'une de l'autre : toutes deux sont citées
BOTH_FICHES = "Visite technique voitures, duplicata carte grise ?"


def with_generator(engine: RagEngine, result: GeneratedAnswer | None) -> tuple[RagEngine, FakeGenerator]:
    generator = FakeGenerator(result)
    copy = RagEngine(
        engine.index, engine.embedder, engine.min_score, generator, fiches=engine.fiches, glossary=engine.glossary
    )
    return copy, generator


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


def test_trace_gives_the_mode_really_used(engine: RagEngine):
    generative, _ = with_generator(
        engine, GeneratedAnswer(answered=True, answer="La visite coûte 300 DH [T1].", used_documents=["T1"])
    )
    failing, _ = with_generator(engine, None)

    assert generative.answer(BOTH_FICHES).trace.answer_mode == "generative"
    # Génération impossible : la réponse extractive est donnée, et la trace le dit
    assert failing.answer_mode == "generative"
    assert failing.answer(BOTH_FICHES).trace.answer_mode == "extractive"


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
    assert "- Fiche T1 — Visite technique des voitures" in result.answer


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


# --- Sujet de la question : classement et contrôle de pertinence ---

PHONE_QUESTION = "Quelle sanction pour le téléphone au volant ?"


class FixedQueryEmbedder:
    """La question a toujours le même vecteur : chaque test choisit les similarités des passages."""

    id = "question-fixe"

    def embed_query(self, text: str) -> np.ndarray:
        return np.array([1.0, 0.0], dtype=np.float32)

    def embed_passages(self, texts):
        raise AssertionError("l'index de ces tests est construit à la main")


def themed_engine(*rows: tuple[str, str, tuple[str, ...], float]) -> RagEngine:
    """Moteur sur des passages (fiche, section, thèmes, similarité avec la question)."""
    passages = [
        Passage(f"{doc}-{i}", i, doc, f"Fiche {doc}", "Titre", section, f"texte {section}", None, themes=themes)
        for i, (doc, section, themes, _) in enumerate(rows, 1)
    ]
    vectors = np.array([[s, np.sqrt(1 - s * s)] for *_, s in rows], dtype=np.float32)
    return RagEngine(VectorIndex(passages, vectors, "test"), FixedQueryEmbedder(), 0.5, domain_filter=False)


def test_bonus_goes_to_passages_on_the_asked_subject_not_on_the_general_domain():
    intent = QueryIntent(frozenset({"telephone", "sanctions", "permis"}))
    similarities = np.array([0.86, 0.85, 0.85])
    themes = [("alcool", "sanctions"), ("telephone", "sanctions"), ("permis",)]

    scores = relevance_scores(similarities, intent, themes)

    # Bonus proportionnel aux thèmes précis partagés ; « permis », trop général, ne compte pas
    np.testing.assert_allclose(scores, [0.86 + W_THEME / 2, 0.85 + W_THEME, 0.85])
    assert relevance_scores(similarities, QueryIntent(frozenset()), themes) is similarities


def test_a_passage_must_treat_the_subject_not_only_the_aspect():
    intent = QueryIntent(frozenset({"telephone", "sanctions"}))

    assert matches_intent(intent, ("telephone",))
    assert not matches_intent(intent, ("alcool", "sanctions"))
    # Pour le Résumé ajouté en tête, l'aspect demandé suffit
    assert matches_intent(intent, ("sanctions",), aspect_suffices=True)
    assert not matches_intent(intent, ("alcool",), aspect_suffices=True)
    # Question sans thème précis : rien n'est écarté
    assert matches_intent(QueryIntent(frozenset({"permis"})), ())


def test_search_prefers_the_passage_on_the_subject_among_close_ones():
    engine = themed_engine(
        ("R2", "Alcool", ("alcool", "sanctions"), 0.862), ("R3", "2e classe", ("telephone", "sanctions"), 0.856)
    )

    results = engine.retrieve(PHONE_QUESTION, 2)

    assert [r.passage.section for r in results] == ["2e classe", "Alcool"]
    # Le score renvoyé reste la similarité : le contrat d'API ne change pas
    assert results[1].score == pytest.approx(0.862, abs=1e-6)


def test_passage_close_to_the_domain_but_off_the_subject_is_not_cited():
    engine = themed_engine(("R2", "Alcool", ("alcool", "sanctions"), 0.95), ("R2", "Téléphone", ("telephone",), 0.90))

    result = engine.answer(PHONE_QUESTION)

    assert [source.passage.section for source in result.sources] == ["Téléphone"]


def test_without_any_passage_on_the_subject_the_base_has_no_answer():
    engine = themed_engine(("R2", "Alcool", ("alcool", "sanctions"), 0.95), ("R3", "Résumé", ("sanctions",), 0.93))

    result = engine.answer(PHONE_QUESTION)

    # Proches du domaine, mais aucun ne parle du téléphone : on ne répond pas à côté
    assert result.sources == []
    assert "aucune information fiable" in result.answer
    assert result.confidence == 0.95


def test_summary_is_added_only_if_it_treats_the_question():
    by_aspect = themed_engine(
        ("R3", "2e classe", ("telephone", "sanctions"), 0.90), ("R3", "Résumé", ("sanctions",), 0.40)
    )
    other_rules = themed_engine(
        ("R2", "Téléphone", ("telephone",), 0.90), ("R2", "Résumé", ("vitesse", "alcool"), 0.40)
    )

    # Le barème des sanctions répond par l'aspect demandé ; le Résumé des vitesses, non
    assert [s.passage.section for s in by_aspect.answer(PHONE_QUESTION).sources] == ["2e classe", "Résumé"]
    assert [s.passage.section for s in other_rules.answer(PHONE_QUESTION).sources] == ["Téléphone"]


# --- Trace de la réponse ---


def test_trace_lists_the_steps_really_executed_with_their_duration(engine: RagEngine):
    trace = engine.answer("Combien coûte la visite technique ?", top_k=3).trace

    assert [step.name for step in trace.steps] == [
        "analysis",
        "embedding",
        "retrieval",
        "validation",
        "selection",
        "generation",
    ]
    assert all(step.duration_ms >= 0 for step in trace.steps)
    assert trace.total_ms == sum(step.duration_ms for step in trace.steps)
    assert trace.outcome == "answered"
    assert trace.search_query == "Combien coûte la visite technique ?" and not trace.rewritten
    assert trace.retrieved == 3 and trace.on_topic <= trace.above_threshold <= trace.retrieved
    # Les passages qui ont servi à la réponse sont marqués comme tels
    assert any(passage.cited for passage in trace.passages)


def test_trace_stops_where_the_engine_stopped(engine: RagEngine):
    greeting = engine.answer("Bonjour").trace
    off_topic = engine.answer("Recette du couscous aux légumes").trace

    # Une salutation n'est pas cherchée ; une question hors sujet n'est ni sélectionnée ni rédigée
    assert greeting.outcome == "small_talk" and [step.name for step in greeting.steps] == ["analysis"]
    assert off_topic.outcome == "off_topic"
    assert [step.name for step in off_topic.steps][-1] == "validation"
    assert not any(passage.cited for passage in off_topic.passages)


def test_advice_file_is_read_and_matched_to_the_subject(tmp_path: Path):
    path = tmp_path / "conseils.yml"
    path.write_text("- theme: vitesse\n  fr: Ralentissez.\n  en: Slow down.\n- theme: alcool\n  fr: Ne buvez pas.\n")
    advice = load_advice(path)

    assert find_advice(frozenset({"alcool", "vitesse"}), advice).text("en") == "Slow down."  # ordre du fichier
    assert find_advice(frozenset({"alcool"}), advice).text("ar") == "Ne buvez pas."  # le français à défaut
    assert find_advice(frozenset({"permis"}), advice) is None
    assert load_advice(tmp_path / "absent.yml") == []


class LocalGenerator(FakeGenerator):
    """Modèle local simulé : sa réponse doit être suivie des extraits des fiches."""

    model = "qwen3:8b"
    cites_extracts = True


def test_local_model_answer_is_followed_by_the_extracts_of_the_fiches_it_used(engine: RagEngine):
    generator = LocalGenerator(
        GeneratedAnswer(answered=True, answer="La visite coûte 300 DH [T1].", used_documents=["T1"])
    )
    local = RagEngine(
        engine.index, engine.embedder, engine.min_score, generator, fiches=engine.fiches, glossary=engine.glossary
    )

    result = local.answer(BOTH_FICHES)

    drafted, extracts = result.answer.split("\n\n---\n\n")
    assert drafted.startswith("La visite coûte 300 DH [T1].")
    # Les extraits : ceux des seules fiches que le modèle dit avoir utilisées
    assert {item.passage.document_id for item in result.sources} == {"T1"}
    assert "Sources" in extracts
    assert (result.trace.answer_mode, result.trace.model) == ("generative", "qwen3:8b")


def test_claude_answer_is_given_alone(engine: RagEngine):
    generative, _ = with_generator(
        engine, GeneratedAnswer(answered=True, answer="La visite coûte 300 DH [T1].", used_documents=["T1"])
    )

    result = generative.answer(BOTH_FICHES)

    assert result.answer == "La visite coûte 300 DH [T1]."
    assert result.trace.model is None  # le faux générateur n'a pas de nom de modèle
