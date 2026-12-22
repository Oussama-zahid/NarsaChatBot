"""Nettoyage du texte, détection de la langue, thèmes et découpage en passages."""

from nlp.chunking import DEFAULT_MAX_WORDS, chunk_document
from nlp.intent import analyze_question, detect_themes, themes_in_order
from nlp.rewrite import QueryRewriter, initial_sound
from nlp.text import detect_language, first_url, is_in_domain, is_purchase_advice, is_small_talk, to_plain_text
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


def test_the_arabic_summary_is_indexed_in_a_twin_of_the_first_summary_passage():
    body = "*Résumé.* La visite est annuelle.\n\n**Frais.** 200 DH."
    passages = chunk_document("T1", "Fiche T1", "Titre", body, default_url=None, translated_summary="الفحص سنوي.")

    twin = passages[-1]
    assert [p.id for p in passages] == ["T1-1", "T1-2", "T1-ar"]
    # Même section et même extrait affiché que le Résumé ; seul le texte indexé est en arabe
    assert (twin.section, twin.text, twin.position) == ("Résumé", "La visite est annuelle.", 1)
    assert "الفحص سنوي." in twin.embedding_text() and "annuelle" not in twin.embedding_text()
    assert "الفحص" not in passages[0].embedding_text()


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
        "C'est quoi l'ATF ?",  # sigle du lexique propre à la route
    ]:
        assert is_in_domain(question), question


def test_questions_without_domain_vocabulary_are_off_topic():
    for question in [
        "Quelle est la recette du couscous ?",
        "Comment obtenir un passeport biométrique ?",
        "Donne-moi n'importe quelle blague",
        "What is the weather like in Paris?",
        "ما هي عاصمة اليابان؟",
        "Quel est le prix TTC de ce téléphone ?",  # sigle du lexique, mais pas propre à la route
    ]:
        assert not is_in_domain(question), question


def test_question_themes_name_its_precise_subject():
    assert detect_themes("Quelle est la distance de sécurité sur autoroute ?") == ("distance_securite",)
    assert detect_themes("Quelle est la vitesse maximale sur autoroute ?") == ("vitesse",)
    phone = "Quelle est la sanction pour utilisation du téléphone au volant ?"
    assert detect_themes(phone) == ("telephone", "sanctions")
    assert detect_themes("Que faire en cas d'accident avec blessés ?") == ("accident", "blesses_secours")
    assert detect_themes("ما هي عقوبة استعمال الهاتف أثناء السياقة؟") == ("telephone", "sanctions")
    assert detect_themes("What is the braking distance at 100 km/h?") == ("distance_freinage", "vitesse")


def test_a_word_out_of_its_context_does_not_make_a_theme():
    # Le numéro de téléphone d'un service n'est pas le téléphone au volant
    assert "telephone" not in detect_themes("Quel est le numéro de téléphone de la NARSA ?")
    # « dépassement de la vitesse » parle de vitesse, pas de la manœuvre de dépassement…
    assert detect_themes("Amende pour dépassement de la vitesse autorisée") == ("vitesse", "sanctions")
    # … mais « dépassement défectueux » en est bien une, même si « dé » commence comme « de »
    assert detect_themes("dépassement défectueux") == ("depassement",)


def test_the_subject_of_the_question_matters_more_than_the_aspect_asked():
    # Une sanction de l'alcool ne répond pas à une question sur le téléphone
    assert analyze_question("Quelle sanction pour le téléphone au volant ?").required_themes == {"telephone"}
    # Sans sujet précis, l'aspect demandé suffit
    assert analyze_question("Quelles sont les sanctions prévues ?").required_themes == {"sanctions"}
    # « permis » est dans la moitié des fiches : trop général pour écarter un passage
    assert analyze_question("Combien de points sur mon permis ?").specific_themes == set()


def test_passages_get_the_themes_of_their_own_text_not_of_the_fiche_title():
    body = "**Distances de sécurité.** Hors agglomération : 70 m entre véhicules d'un même convoi."
    passages = chunk_document("R2", "Fiche R2", "Règles : vitesse, alcool, téléphone", body, None)

    assert [passage.themes for passage in passages] == [("distance_securite",)]


# --- Réécriture de la question : darija, fautes de frappe ---

REWRITER = QueryRewriter.from_texts(
    ["La vitesse sur autoroute est limitée. Une amende est due. La carte grise est autorisée par l'autorisation."]
)


def test_darija_in_latin_letters_is_translated_word_by_word_and_by_expression():
    assert REWRITER.rewrite("Wach téléphone f yeddi f tomobil mamnou3 ?") == (
        "est-ce que téléphone en main dans voiture interdit ?"
    )
    assert REWRITER.rewrite("Ch7al l'amende dyal la ceinture ?") == "combien l'amende de la ceinture ?"


def test_darija_in_arabic_letters_tolerates_attached_prefixes():
    # « فاليد » = ف + اليد, « فالطوموبيل » = ف + الطوموبيل
    assert REWRITER.rewrite("واش التيليفون فاليد ممنوع فالطوموبيل؟") == (
        "est-ce que téléphone en main interdit voiture؟"
    )


def test_short_darija_words_are_translated_only_in_a_darija_question():
    # « f » existe aussi ailleurs (« catégorie F ») : traduit seulement avec un autre mot de darija
    assert REWRITER.rewrite("permis de catégorie f") == "permis de catégorie f"


def test_typos_are_corrected_towards_road_words_of_the_base_only():
    assert REWRITER.rewrite("vitese sur otoroute") == "vitesse sur autoroute"
    assert REWRITER.rewrite("amande") == "amende"
    # Une forme accordée d'un mot de la base n'est pas une faute
    assert REWRITER.rewrite("autorisée") == "autorisée"
    # Aucun mot routier proche : la question hors sujet reste hors sujet
    assert REWRITER.rewrite("Raconte une blague") == "Raconte une blague"


def test_a_typo_is_corrected_only_towards_a_word_with_the_same_initial_sound():
    rewriter = QueryRewriter.from_texts(["Le véhicule roule sur autoroute ; au feu rouge, il contrôle sa vitesse."])

    # « brûle » est absent de la base mais n'est pas une faute de « roule »
    assert rewriter.rewrite("brûle un feu rouge") == "brûle un feu rouge"
    # Même son initial, écrit autrement
    assert rewriter.rewrite("otoroute") == "autoroute"
    assert initial_sound("controle") == initial_sound("kontrole") == "k"


def test_a_typo_is_corrected_towards_the_closest_word_of_the_base_even_outside_the_road_domain():
    rewriter = QueryRewriter.from_texts(["Pour rouler, il faut renouveler son permis tous les 10 ans."])

    # « rouler » est un mot routier assez proche (0,80), mais « renouveler » l'est bien plus (0,95)
    assert rewriter.rewrite("comment renouvler mon permis ?") == "comment renouveler mon permis ?"
    assert rewriter.rewrite("roulr sans permis") == "rouler sans permis"
    # Aucun mot routier proche : pas de correction, même vers un mot proche de la base
    assert rewriter.rewrite("renouveller") == "renouveller"


def test_new_themes_name_seatbelt_helmet_pedestrians_children_and_signs():
    assert set(detect_themes("Est-il obligatoire de porter la ceinture ?")) == {"ceinture"}
    assert set(detect_themes("Le casque est-il obligatoire à moto ?")) == {"casque"}
    assert "pietons" in detect_themes("Un piéton engagé est-il prioritaire ?")
    assert "enfants" in detect_themes("À quel âge s'asseoir à l'avant ?")
    assert set(detect_themes("Que signifie un feu rouge clignotant ?")) == {"feux"}
    assert set(detect_themes("Que faire devant un panneau stop ?")) == {"signalisation", "stop"}
    assert set(detect_themes("Peut-on franchir une ligne continue ?")) == {"lignes_continues"}
    # L'éclairage et la signalisation d'un véhicule (visite technique) ne sont pas des panneaux
    assert "signalisation" not in detect_themes("5. éclairage et signalisation ;")


def test_the_front_seat_belongs_to_the_children_theme():
    assert "enfants" in detect_themes("Mon fils de 8 ans peut-il voyager devant ?")
    assert "enfants" in detect_themes("Can a child sit in the front seat?")
    # « devant un panneau » n'est pas une place dans la voiture
    assert "enfants" not in detect_themes("Que faire devant un panneau stop ?")


def test_purchase_advice_is_recognized_only_without_a_procedure():
    for question in (
        "Quel siège auto choisir pour un bébé ?",
        "Quel est le meilleur GPS pour la voiture ?",
        "Combien coûte un siège enfant homologué ?",
        "Quelle voiture acheter avec un budget de 100 000 DH ?",
    ):
        assert is_purchase_advice(question), question
    for question in (
        "Combien coûte la visite technique ?",
        "Quelle catégorie de permis choisir pour une moto ?",
        "Je vais acheter une voiture d'occasion, que vérifier ?",
        "Quelle est la meilleure façon de récupérer des points ?",
        "Le conducteur marque un temps d'arrêt au stop ?",
    ):
        assert not is_purchase_advice(question), question


def test_a_road_subject_makes_a_question_in_domain_without_domain_word():
    question = "Que signifie un feu rouge clignotant ?"

    assert not is_in_domain(question)
    assert analyze_question(question).is_road_question
    assert not analyze_question("Comment ouvrir un compte bancaire ?").is_road_question


def test_themes_in_order_follow_the_text():
    assert themes_in_order("Ilyas roule à 90 km/h et ne tient pas son téléphone en main.") == ["vitesse", "telephone"]
