"""Choix des passages cités et mise en forme de la réponse extractive."""

import time
from pathlib import Path

from nlp.chunking import Passage
from nlp.intent import analyze_question
from rag.answer import (
    RetrievedPassage,
    arabic_summary,
    compose_extractive_answer,
    compose_hybrid_answer,
    relevant_lines,
    select_cited_passages,
)
from rag.fiches import FicheText, build_fiche_texts, is_official
from rag.glossary import MAX_TERMS, find_terms, load_glossary
from rag.knowledge import Document


def retrieved(
    document_id: str, position: int, score: float, section: str = "Frais", text: str | None = None
) -> RetrievedPassage:
    passage = Passage(
        id=f"{document_id}-{position}",
        position=position,
        document_id=document_id,
        document_label=f"Fiche {document_id}",
        titre="Titre",
        section=section,
        text=text or f"passage {document_id}-{position}",
        url=None,
    )
    return RetrievedPassage(passage, score)


def fiche(
    sections: dict[str, str], example: str = "", official=(), other=(), consulted: str = "", summary_ar: str = ""
) -> FicheText:
    return FicheText(sections, example, tuple(official), tuple(other), consulted, summary_ar)


# --- Passages cités ---


def test_closest_fiche_gets_two_passages_and_close_fiches_one():
    ranked = [retrieved("A", 3, 0.90), retrieved("A", 1, 0.89), retrieved("A", 2, 0.88)]
    ranked += [retrieved("B", 1, 0.885), retrieved("B", 2, 0.88), retrieved("C", 1, 0.88), retrieved("D", 1, 0.87)]

    cited = select_cited_passages(ranked)
    answer = compose_extractive_answer(cited, "fr")

    # 3 fiches au plus : 2 passages pour la première, 1 pour les suivantes ; D n'est pas citée
    assert [item.passage.id for item in cited] == ["A-3", "A-1", "B-1", "C-1"]
    # Sans le texte des fiches, les passages d'une même section suivent l'ordre de la fiche
    assert answer.index("passage A-1") < answer.index("passage A-3")
    assert "passage D-1" not in answer
    # La fiche la plus proche commence la réponse, sans intitulé ; les autres sont annoncées
    assert "### Fiche A" not in answer
    assert answer.index("passage A-3") < answer.index("Autres fiches proches") < answer.index("### Fiche B")


def test_distant_fiches_and_annex_only_fiches_are_not_cited():
    ranked = [retrieved("A", 1, 0.90), retrieved("B", 4, 0.89, "Points incertains"), retrieved("C", 1, 0.87)]

    cited = select_cited_passages(ranked)

    # B n'apporte qu'une section annexe ; C est à plus de 0,025 de la première fiche
    assert [item.passage.id for item in cited] == ["A-1"]
    assert select_cited_passages([]) == []


def test_annex_sections_of_the_closest_fiche_are_cited_only_without_anything_else():
    ranked = [retrieved("A", 9, 0.90, "Points incertains"), retrieved("A", 2, 0.85), retrieved("A", 3, 0.84)]

    assert [item.passage.id for item in select_cited_passages(ranked)] == ["A-2", "A-3"]
    assert [item.passage.id for item in select_cited_passages(ranked[:1])] == ["A-9"]


def test_overview_documents_are_never_cited_as_other_fiches():
    ranked = [retrieved("A", 1, 0.90), retrieved("presentation", 1, 0.89), retrieved("B", 1, 0.89)]

    cited = select_cited_passages(ranked, overviews={"presentation"})

    assert [item.passage.id for item in cited] == ["A-1", "B-1"]
    # En première position, une présentation reste citée : c'est le document le plus proche
    assert select_cited_passages(ranked[1:], overviews={"presentation"})[0].passage.id == "presentation-1"


# --- Mise en forme ---


def test_each_cited_section_is_shown_once_with_its_lists_and_tables():
    passages = [
        retrieved("A", 1, 0.9, "Étapes", "1. Déposer la demande."),
        retrieved("A", 2, 0.8, "Étapes", "2. Payer."),
        retrieved("B", 1, 0.7, "Titre", "Voiture — Prix : 200 DH"),
    ]
    fiches = {
        "A": fiche({"Étapes": "1. Déposer la demande.\n2. Payer."}),
        "B": fiche({"Titre": "| Catégorie | Prix |\n|---|---|\n| Voiture | 200 DH |"}),
    }

    answer = compose_extractive_answer(passages, "fr", fiches)

    # Deux passages de la même section : la section n'apparaît qu'une fois.
    # Une liste doit commencer sur sa propre ligne, sinon le Markdown ne la reconnaît pas.
    assert answer.count("**Étapes.**\n\n1. Déposer la demande.\n2. Payer.") == 1
    # Section sans intitulé propre (texte placé sous le titre) : pas d'intitulé répété
    assert "### Fiche B\n\n| Catégorie | Prix |\n|---|---|\n| Voiture | 200 DH |" in answer


def test_from_a_long_section_only_the_cited_lines_are_shown():
    section = "Un délit est jugé.\n\n| Délit | Peine |\n|---|---|\n| Alcool | 6 mois |\n| Fuite | 2 ans |"
    passage = retrieved("R6", 2, 0.9, "Résumé", "Fuite — Peine : 2 ans")

    answer = compose_extractive_answer([passage], "fr", {"R6": fiche({"Résumé": section})})

    # La ligne citée garde son tableau : en-tête, séparateur, puis la ligne elle-même. Le Résumé
    # est la réponse directe : il commence la réponse, sans intitulé
    assert answer.startswith("| Délit | Peine |\n|---|---|\n| Fuite | 2 ans |")
    assert "Alcool" not in answer
    assert "Un délit est jugé." not in answer


def test_a_cited_line_announcing_a_list_brings_the_whole_list():
    section = "- **Plafond** (art. 100) :\n  - 16 points pour un délit ;\n  - 12 points sinon.\n- Payer vaut aveu."
    passage = retrieved("G7", 3, 0.9, "Conditions", "- Plafond (art. 100) :\n- 16 points pour un délit ;")

    answer = compose_extractive_answer([passage], "fr", {"G7": fiche({"Conditions": section})})

    # Le passage s'arrête au premier plafond : le second est quand même affiché, pas la suite
    assert "  - 12 points sinon." in answer
    assert "Payer vaut aveu" not in answer


def test_summary_first_then_answer_then_example_then_annexes():
    passages = [
        retrieved("A", 5, 0.90, "Textes de référence", "Loi 52-05, art. 69."),
        retrieved("A", 3, 0.89, "Frais", "Visite : 200 DH."),
        retrieved("A", 1, 0.80, "Résumé", "La visite est annuelle."),
    ]
    sections = {
        "Textes de référence": "Loi 52-05, art. 69.",
        "Frais": "Visite : 200 DH.",
        "Résumé": "La visite est annuelle.",
    }
    answer = compose_extractive_answer(passages, "fr", {"A": fiche(sections, example="Karim paie 200 DH.")})

    order = ["La visite est annuelle.", "**Frais.**", "**Exemple.** Karim paie 200 DH.", "**Textes de référence.**"]
    assert [answer.index(part) for part in order] == sorted(answer.index(part) for part in order)


def test_an_arabic_question_starts_with_the_arabic_summary_of_its_subject():
    passages = [retrieved("A", 2, 0.90, "Ceinture", "Obligatoire à l'avant.")]
    summary_ar = "حزام السلامة إجباري في المقاعد الأمامية (المادة 7). السرعة القصوى 60 كلم/س."
    fiches = {"A": fiche({"Ceinture": "Obligatoire à l'avant."}, summary_ar=summary_ar)}
    intent = analyze_question("هل حزام السلامة إجباري؟")

    answer = compose_extractive_answer(passages, "ar", fiches, intent=intent)

    # La phrase sur la ceinture, avant le texte français ; pas celle sur la vitesse
    assert answer.index("حزام السلامة إجباري") < answer.index("Obligatoire à l'avant.")
    assert "السرعة القصوى" not in answer
    # En français, pas de résumé arabe
    assert "حزام" not in compose_extractive_answer(passages, "fr", fiches, intent=intent)


def test_an_arabic_summary_that_does_not_cite_the_subject_is_not_shown():
    intent = analyze_question("هل حزام السلامة إجباري؟")

    assert arabic_summary("السرعة القصوى 60 كلم/س.", intent) == ""
    assert arabic_summary("", intent) == ""


def test_only_the_closest_fiche_shows_its_example():
    passages = [retrieved("A", 1, 0.9), retrieved("B", 1, 0.89)]
    fiches = {"A": fiche({}, example="Exemple de A."), "B": fiche({}, example="Exemple de B.")}

    answer = compose_extractive_answer(passages, "fr", fiches)

    assert "Exemple de A." in answer
    assert "Exemple de B." not in answer


def test_example_is_shown_only_if_it_treats_the_subject_of_the_question():
    passages = [retrieved("R2", 1, 0.9, "Distances de sécurité")]
    fiches = {"R2": fiche({}, example="Ilyas roule à 90 km/h et ne tient pas son téléphone en main.")}

    distance = compose_extractive_answer(passages, "fr", fiches, intent=analyze_question("Distance de sécurité ?"))
    speed = compose_extractive_answer(passages, "fr", fiches, intent=analyze_question("Vitesse sur autoroute ?"))

    assert "Ilyas" not in distance
    assert "Ilyas" in speed


def test_example_must_be_first_about_the_subject_of_the_question():
    passages = [retrieved("R2", 1, 0.9, "Téléphone")]
    fiches = {"R2": fiche({}, example="Ilyas roule à 90 km/h et ne tient pas son téléphone en main.")}

    phone = compose_extractive_answer(passages, "fr", fiches, intent=analyze_question("Téléphone au volant ?"))

    # L'exemple parle d'abord de vitesse : il ne répond pas à une question sur le téléphone
    assert "Ilyas" not in phone


# --- Ce qui traite du sujet de la question ---

SANCTIONS = (
    "(art. 185) **[Officiel]** :\n- refus de priorité ;\n- **non-port de la ceinture** ;\n"
    "- **téléphone tenu en main** ;\n- surcharge de 10 à 30 %."
)


def test_from_a_list_only_the_items_about_the_subject_are_kept():
    kept = relevant_lines(SANCTIONS, analyze_question("Quelle sanction pour le téléphone au volant ?"))

    assert kept == "(art. 185) **[Officiel]** :\n- **téléphone tenu en main** ;"


def test_a_question_without_subject_keeps_everything():
    question = analyze_question("Quelles sont les contraventions de 2e classe ?")  # l'aspect seul

    assert relevant_lines(SANCTIONS, question) == SANCTIONS


def test_table_rows_about_another_subject_are_removed_when_none_is_about_the_subject():
    table = "| Excès | Classe |\n|---|---|\n| Moins de 20 km/h | 3e classe |\n| 20 à 30 km/h | 2e classe |"

    kept = relevant_lines(f"Texte.\n\n{table}", analyze_question("Sanction du téléphone au volant ?"))

    # Les lignes parlent de sanctions, mais de vitesse : en-tête et lignes disparaissent
    assert kept == "Texte."


def test_an_unusual_line_is_filtered_in_linear_time():
    # Un lien suivi de milliers d'espaces : l'ancienne expression des étiquettes et des liens
    # revenait en arrière en cascade (2 s pour cette ligne), la nouvelle la lit en quelques ms
    line = "La vitesse est limitée sur autoroute. ([Loi 52-05](https://a.ma/x)" + " " * 20_000 + "x"
    started = time.perf_counter()
    relevant_lines(line, analyze_question("Quelle vitesse sur autoroute ?"), summary=True)
    assert time.perf_counter() - started < 0.5


def test_summary_sentences_about_another_subject_are_removed_with_their_evidence_tag():
    summary = (
        "Les vitesses maximales sont de **120 km/h sur autoroute**. Un conducteur probatoire est limité à 90 km/h. "
        "L'alcool au volant est un **délit dès 0,20 g/l**. **[Texte reproduit]** ([Décret](https://maroctl.com/d))"
    )
    speed = analyze_question("Vitesse maximale sur autoroute ?")

    kept = relevant_lines(summary, speed, summary=True)

    assert kept == (
        "Les vitesses maximales sont de **120 km/h sur autoroute**. Un conducteur probatoire est limité à 90 km/h. "
        "**[Texte reproduit]** ([Décret](https://maroctl.com/d))"
    )
    # Une autre section traite d'un seul sujet : ses phrases restent
    assert relevant_lines(summary, speed) == summary
    # Rien à retirer : la ligne reste telle qu'elle est écrite
    unchanged = "Limite : 120 km/h. **[Officiel]**"
    assert relevant_lines(unchanged, speed, summary=True) == unchanged


def test_advice_is_shown_with_its_source():
    answer = compose_extractive_answer([retrieved("A", 1, 0.9)], "fr", advice="Rangez votre téléphone.")

    tip = "**Conseil de prévention :** Rangez votre téléphone. ([OMS – Road traffic injuries](https://www.who.int/"
    assert tip in answer


def test_official_sources_are_listed_with_their_links_and_date():
    official = [
        ("NARSA – Duplicata", "https://khadamatnarsa.ma/fr/duplicata"),
        ("Loi 52-05", "https://adala.justice.gov.ma/loi"),
    ]
    other = [("maroctl.com", "https://maroctl.com/x")]
    answers = {
        language: compose_extractive_answer(
            [retrieved("A", 1, 0.9)], language, {"A": fiche({}, official=official, other=other, consulted="2026-12-17")}
        )
        for language in ("fr", "en")
    }

    links = (
        "[NARSA – Duplicata](https://khadamatnarsa.ma/fr/duplicata) ({0}) · "
        "[Loi 52-05](https://adala.justice.gov.ma/loi) ({0})"
    )
    assert f"**Sources**\n\n- Fiche A (consultées le 17/12/2026) : {links.format('officielle')}" in answers["fr"]
    assert f"**Sources**\n\n- Fiche A (consulted on 17/12/2026): {links.format('official')}" in answers["en"]
    # 2 liens au plus par fiche, les officiels d'abord
    assert "maroctl.com" not in answers["fr"]


def test_links_of_the_displayed_lines_are_listed_first():
    passage = retrieved("A", 1, 0.9, "Frais", "Visite : 200 DH (maroctl.com).")
    sections = {"Frais": "Visite : 200 DH ([maroctl.com](https://maroctl.com/x))."}
    official = [("NARSA", "https://narsa.ma/a"), ("Loi", "https://adala.justice.gov.ma/b")]

    answer = compose_extractive_answer([passage], "fr", {"A": fiche(sections, official=official)})

    # La source qui appuie la ligne affichée passe avant les sources générales de la fiche
    assert "- Fiche A : [maroctl.com](https://maroctl.com/x) · [NARSA](https://narsa.ma/a) (officielle)" in answer


def test_unofficial_sources_are_not_marked_official():
    answer = compose_extractive_answer(
        [retrieved("A", 1, 0.9)], "fr", {"A": fiche({}, other=[("Presse", "https://presse.ma/a")])}
    )

    assert "- Fiche A : [Presse](https://presse.ma/a)\n" in answer


def test_fiche_texts_read_sections_example_and_sources():
    body = (
        "# Fiche A — Titre\n\n*Résumé.* Court résumé.\n\n**Exemple.** Karim paie.\n\n"
        "**Sources (consultées le 2026-12-17).** [NARSA](https://narsa.ma/fr) ; [Presse](https://presse.ma/a) ; "
        "[NARSA bis](https://narsa.ma/fr)"
    )
    document = Document("A", "Titre", "d", "fiche", "2026-12-17", ("https://narsa.ma/fr",), body)
    without_list = Document("B", "Titre", "d", "fiche", "", ("https://www.e-rokhsati.narsa.gov.ma/x",), "Texte.")

    texts = build_fiche_texts([document, without_list])

    assert texts["A"].sections["Résumé"] == "Court résumé."
    assert texts["A"].example == "Karim paie."
    assert texts["A"].official_sources == (("NARSA", "https://narsa.ma/fr"),)  # adresse en double retirée
    assert texts["A"].other_sources == (("Presse", "https://presse.ma/a"),)
    # Sans section « Sources » : adresses de l'en-tête, nommées par leur site
    assert texts["B"].official_sources == (("e-rokhsati.narsa.gov.ma", "https://www.e-rokhsati.narsa.gov.ma/x"),)


def test_official_sites_are_the_narsa_and_the_state():
    assert is_official("https://khadamatnarsa.ma/fr/services")
    assert is_official("https://adala.justice.gov.ma/api/loi.pdf")
    assert is_official("https://www.narsa.ma/fr")
    assert not is_official("https://maroctl.com/routier")
    assert not is_official("https://fakenarsa.ma/")


# --- Lexique ---

GLOSSARY = """
- terme: ATF
  fr: amende transactionnelle et forfaitaire
  en: transactional fixed fine
- terme: AT
  formes: [AT, admission temporaire]
  fr: admission temporaire
- terme: Fourrière
  formes: [fourrière, mise en fourrière]
  fr: lieu où le véhicule est gardé
"""


def test_glossary_terms_are_found_in_order_with_their_definition(tmp_path: Path):
    path = tmp_path / "glossaire.yml"
    path.write_text(GLOSSARY, encoding="utf-8")
    glossary = load_glossary(path)

    # Un lien cite une source : ni son texte ni son adresse ne comptent
    text = "Mise en FOURRIERE, puis paiement de l'ATF ([AT, art. 2](https://site.ma/AT))."
    assert find_terms(text, glossary, "fr") == [
        ("Fourrière", "lieu où le véhicule est gardé"),
        ("ATF", "amende transactionnelle et forfaitaire"),
    ]
    # Traduction quand elle existe, sinon le français
    assert find_terms("ATF et fourrière", glossary, "en")[0] == ("ATF", "transactional fixed fine")
    assert find_terms("ATF et fourrière", glossary, "en")[1][1] == "lieu où le véhicule est gardé"
    # Un sigle respecte la casse : « at » n'est pas « AT »
    assert find_terms("look at this", glossary, "fr") == []
    assert load_glossary(tmp_path / "absent.yml") == []


def test_glossary_shows_a_limited_number_of_terms(tmp_path: Path):
    path = tmp_path / "glossaire.yml"
    path.write_text("".join(f"- terme: T{i}X\n  fr: définition {i}\n" for i in range(10)), encoding="utf-8")
    glossary = load_glossary(path)

    passage = retrieved("A", 1, 0.9, text=" ".join(f"T{i}X" for i in range(10)))
    answer = compose_extractive_answer([passage], "fr", glossary=glossary)

    assert f"**T{MAX_TERMS - 1}X** : définition {MAX_TERMS - 1}" in answer
    assert f"**T{MAX_TERMS}X**" not in answer
    assert answer.index("**Lexique**") < answer.index("> Ces extraits")


# --- Réponse hybride (modèle local) ---


def test_hybrid_answer_gives_the_drafted_answer_then_the_exact_extracts():
    passage = retrieved("C5", 1, 0.9, text="La visite coûte **200 DH HT**.")

    answer = compose_hybrid_answer(" La visite coûte 200 DH [C5]. ", [passage], "fr")

    assert answer.startswith("La visite coûte 200 DH [C5].\n\n*Réponse rédigée automatiquement")
    drafted, extracts = answer.split("\n\n---\n\n")
    assert "ce sont les extraits qui font foi" in drafted
    assert extracts.startswith("**Ce que disent les fiches (extraits exacts) :**")
    assert "La visite coûte **200 DH HT**." in extracts
    # Sans lexique ni conseil : l'avertissement final suit directement les extraits
    assert "Lexique" not in answer and "Conseil" not in answer


def test_hybrid_answer_in_arabic_keeps_the_announcement_of_the_extracts():
    passage = retrieved("C5", 1, 0.9, text="La visite coûte **200 DH HT**.")

    answer = compose_hybrid_answer("تكلف الزيارة 200 درهم [C5].", [passage], "ar")

    drafted, extracts = answer.split("\n\n---\n\n")
    assert "نموذج لغوي محلي" in drafted
    assert extracts.startswith("*إليك ما تقوله بطاقات قاعدة معارف NARSA")
