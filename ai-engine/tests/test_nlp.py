"""Nettoyage du texte, détection de la langue et découpage en passages."""

from nlp.chunking import DEFAULT_MAX_WORDS, chunk_document
from nlp.text import detect_language, first_url, is_in_domain, is_small_talk, to_plain_text
from rag.engine import build_passages
from rag.knowledge import load_documents
from tests.conftest import REAL_KNOWLEDGE_DIR


def test_markdown_is_turned_into_plain_text():
    markdown = "*Résumé.* Valable **10 ans**. **[Officiel]** ([Loi 52-05](https://adala.ma/loi))"

    assert to_plain_text(markdown) == "Résumé. Valable 10 ans. [Officiel] (Loi 52-05)"
    assert first_url(markdown) == "https://adala.ma/loi"
    assert first_url("aucun lien") is None


def test_each_table_row_repeats_the_column_headers():
    table = (
        "Tarifs :\n| Catégorie | Visite | Visite complémentaire |\n|---|---|---|\n"
        "| Véhicule léger | 200 DH | 70 DH |\n| Poids lourd | 350 DH | |\nFin."
    )

    assert to_plain_text(table) == (
        "Tarifs :\n"
        "Véhicule léger — Visite : 200 DH ; Visite complémentaire : 70 DH\n"
        "Poids lourd — Visite : 350 DH\n"
        "Fin."
    )


def test_language_detection():
    assert detect_language("كيف أجدد رخصة السياقة؟") == "ar"
    assert detect_language("Comment renouveler mon permis ?") == "fr"
    assert detect_language("123 ?") == "fr"
    assert detect_language("How can I renew my driving licence?") == "en"
    assert detect_language("Is car insurance mandatory in Morocco?") == "en"
    # « car » et « a » existent aussi en français : ils ne font pas basculer vers l'anglais
    assert detect_language("Il a une voiture, car il travaille loin") == "fr"
    assert detect_language("Hello") == "en"


def test_small_talk_is_recognised_but_not_real_questions():
    for message in ("Bonjour", "Merci beaucoup pour ton aide !", "Ça va ?", "Hello", "مرحبا، كيف حالك؟", "Salam"):
        assert is_small_talk(message), message
    for message in ("Bonjour, comment renouveler mon permis ?", "Merci, et pour une moto ?", "?", "permis"):
        assert not is_small_talk(message), message


def test_sections_follow_the_fiche_grid_and_skip_sources():
    body = (
        "# Fiche T1 — Titre\n\n*Résumé.* Premier point.\n\n**Frais.** 300 DH ([Guide](https://g.ma)).\n\n"
        "**[Secondaire]**\n\n**Sources (consultées le 2026-12-17).** [Guide](https://g.ma)"
    )
    passages = chunk_document("T1", "Fiche T1 — Titre", "Titre", body, default_url="https://defaut.ma")

    assert [(p.section, p.text) for p in passages] == [
        ("Résumé", "Premier point."),
        ("Frais", "300 DH (Guide).\n[Secondaire]"),
    ]
    assert [p.url for p in passages] == ["https://defaut.ma", "https://g.ma"]
    assert [p.id for p in passages] == ["T1-1", "T1-2"]


def test_long_sections_are_split_between_sentences():
    sentence = "Une phrase de huit mots pour remplir la section."
    body = "*Résumé.* " + " ".join([sentence] * 20)
    passages = chunk_document("T1", "Fiche T1", "Titre", body, default_url=None, max_words=20)

    assert len(passages) > 1
    assert all(p.text.startswith("Une phrase") and p.text.endswith("section.") for p in passages)
    assert all(len(p.text.split()) <= 20 for p in passages)


def test_embedding_text_has_context_but_no_urls():
    passage = chunk_document("T1", "Fiche T1", "Titre", "**Où.** En ligne (https://e.ma/x) ; ou en agence.", None)[0]

    assert passage.embedding_text() == "Titre. Où. En ligne ; ou en agence."
    assert "https://e.ma/x" in passage.text


def test_translated_titles_are_indexed_but_not_displayed():
    body = "**Où.** En agence."
    passage = chunk_document("T1", "Fiche T1", "Titre", body, None, translated_titles="عنوان / Title")[0]

    assert passage.embedding_text() == "Titre (عنوان / Title). Où. En agence."
    assert passage.text == "En agence."


def test_real_knowledge_base_gives_short_passages_for_every_document():
    documents = load_documents(REAL_KNOWLEDGE_DIR)
    passages = build_passages(documents)

    assert {p.document_id for p in passages} == {d.id for d in documents}
    # La dernière fenêtre d'une section peut recevoir un court reliquat (moins de 8 mots)
    assert max(len(p.text.split()) for p in passages) < DEFAULT_MAX_WORDS + 8
    assert not any(p.section.startswith("Sources") for p in passages)
    assert all(p.url is None or p.url.startswith("http") for p in passages)
    # Les étiquettes de preuve restent dans le texte : la réponse doit pouvoir les citer
    assert any("[Officiel]" in p.text for p in passages)


def test_domain_vocabulary_recognises_road_questions_in_every_language():
    for question in [
        "Combien coûte la visite technique ?",
        "Je conduisais trop vite, que risque-t-il ?",
        "Où faire immatriculer ma moto ?",
        "كم ثمن الفحص التقني للسيارة؟",
        "بغيت نجدد البيرمي",  # darija en lettres arabes
        "How do I pay a speed camera fine?",
        "Comment renouveler mon permis ? Et si je l'ai perdu ?",  # relance complétée
    ]:
        assert is_in_domain(question), question


def test_questions_without_domain_vocabulary_are_off_topic():
    for question in [
        "Quelle est la recette du couscous ?",
        "Comment obtenir un passeport biométrique ?",
        "Donne-moi n'importe quelle blague",
        "What is the weather like in Paris?",
        "ما هي عاصمة اليابان؟",
    ]:
        assert not is_in_domain(question), question
