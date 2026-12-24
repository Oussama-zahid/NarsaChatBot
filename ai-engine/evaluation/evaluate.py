"""Évaluation de l'AI Engine sur des jeux de questions annotées.

Chaque ligne donne la question, la ou les fiches qui contiennent la réponse (`expected` ; liste
vide : la réponse n'est pas dans la base, le chatbot doit dire qu'il n'a rien trouvé), parfois
les faits que la réponse doit contenir (`facts` ; « a|b » : l'un ou l'autre) et, pour une
relance, les questions précédentes (`history`). Trois jeux :
- dev   (questions.jsonl)       : sert à régler le système (passages, seuil, thèmes…) ;
- test  (questions_test.jsonl)  : jamais utilisé pour régler, seulement pour vérifier qu'une
  amélioration se généralise à des questions que le réglage n'a pas vues ;
- test2 (questions_test2.jsonl) : écrit le 21 décembre 2026, avant les corrections tirées des
  échecs du jeu test, et jamais utilisé pour régler : la mesure la plus neutre (arabe, darija,
  anglais, relances, pièges hors sujet).

Mesures, sur la réponse réellement renvoyée en mode extractif (sans modèle de langage) :
- recherche (fiches classées par leur meilleur passage) : hit@1, hit@5, P@5, R@5, MRR, NDCG@5 ;
- réponse :
  - F1 : « répondre quand il faut, avec la bonne fiche » (voir `answer_f1`) ; départage les modèles
    dans select_model.py ;
  - précision du contexte : part des passages cités qui viennent d'une fiche attendue ;
  - rappel du contexte : part des faits attendus présents dans les passages cités ;
  - couverture des faits : part des faits attendus présents dans la réponse ;
  - fidélité : part des fragments de la réponse (phrases de 3 mots ou plus) qu'on retrouve mot
    pour mot dans la base (fiches, lexique, messages fixes) : une phrase introuvable serait
    inventée. En mode extractif, la recomposition ne doit jamais descendre sous 100 % ;
  - longueur de la réponse, en mots, avertissement final exclu ;
- fiabilité : réponses avec au moins un fragment introuvable (hallucinations), articles de loi
  cités présents dans les fiches sources, réponses hors sujet (aucune fiche attendue citée),
  refus corrects (rien trouvé pour une question hors base) et refus à tort ;
- performance : temps de calcul de la réponse (moyenne, P95), taux d'erreur. L'AI Engine n'a pas
  de cache de réponses : le taux de succès du cache est sans objet.

Lancement (depuis ai-engine/), avec le vrai modèle :
    python -m evaluation.evaluate                       # les trois jeux, résumé
    python -m evaluation.evaluate test -v               # un jeu, question par question
    python -m evaluation.evaluate --json mesures.json   # mesures enregistrées, pour comparer
"""

import argparse
import json
import math
import re
import statistics
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from config import get_settings
from nlp.intent import analyze_question
from nlp.text import fold, is_in_domain, to_plain_text
from rag.advice import ADVICE_SOURCE
from rag.answer import fixed_texts, source_labels
from rag.engine import RagEngine, build_search_query, create_engine

EVALUATION_DIR = Path(__file__).parent
QUESTION_SETS = {
    "dev": EVALUATION_DIR / "questions.jsonl",
    "test": EVALUATION_DIR / "questions_test.jsonl",
    "test2": EVALUATION_DIR / "questions_test2.jsonl",
}
# Assez de passages pour classer une vingtaine de documents distincts
SEARCH_DEPTH = 60
K = 5
# Un fragment plus court (« Vitesse. ») ne prouve rien : il n'est pas vérifié
MIN_FRAGMENT_WORDS = 3

# Une seule espace suffit : le texte est déjà normalisé (normalize), sans espaces multiples
_FRAGMENT_END = re.compile(r"(?<=[.;:!?])\s|\s—\s")
_LEGAL_REFERENCE = re.compile(r"\b(?:art\.|article)\s*(\d+)", re.IGNORECASE)
_SPACES = re.compile(r"[ \t  ]+")


def load_questions(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def normalize(text: str) -> str:
    """Texte comparable : sans Markdown, accents, majuscules ni espaces multiples (insécables compris)."""
    lines = (_SPACES.sub(" ", fold(line).replace("*", "")).strip() for line in to_plain_text(text).splitlines())
    return "\n".join(line for line in lines if line)


def document_ranking(engine: RagEngine, query: str) -> tuple[list[str], float]:
    """Documents dans l'ordre de leur meilleur passage, et score du meilleur passage."""
    results = engine.retrieve(query, SEARCH_DEPTH)
    ranking: list[str] = []
    for item in results:
        if item.passage.document_id not in ranking:
            ranking.append(item.passage.document_id)
    return ranking, (results[0].score if results else 0.0)


class AnswerChecker:
    """Vérifie une réponse contre tout ce que l'AI Engine a le droit d'afficher."""

    def __init__(self, engine: RagEngine):
        texts = list(fixed_texts())
        for passage in engine.index.passages:
            texts += [passage.document_label, passage.section]
        for fiche in engine.fiches.values():
            # « **Contestation judiciaire** (art. 230 à 235) : » : intitulé et début de section sur une ligne
            texts += [f"{label}\n{label} {markdown}" for label, markdown in fiche.sections.items()]
            texts.append(fiche.summary_ar)  # Résumé en arabe, affiché en tête d'une réponse en arabe
        for term in engine.glossary:
            texts += [term.label, *term.definitions.values()]
        for advice in engine.advice:
            texts += list(advice.texts.values())
        texts.append(ADVICE_SOURCE[0])
        self.corpus = "\n".join(normalize(text) for text in texts)
        self.fiche_texts = {
            document_id: normalize("\n".join(fiche.sections.values())) for document_id, fiche in engine.fiches.items()
        }
        self.source_headings = [f"\n\n**{label}**\n\n" for label in source_labels()]

    def content(self, answer: str) -> str:
        """La réponse sans la liste des sources ni l'avertissement final."""
        answer = answer.split("\n\n> ")[0]
        for heading in self.source_headings:
            answer = answer.split(heading)[0]
        return answer

    def fragments(self, answer: str) -> list[str]:
        """Phrases et morceaux de phrase du contenu de la réponse."""
        found = []
        for line in normalize(self.content(answer)).splitlines():
            for fragment in _FRAGMENT_END.split(line.lstrip("-># ").strip()):
                fragment = fragment.strip(" .;:!?()")
                if len(fragment.split()) >= MIN_FRAGMENT_WORDS:
                    found.append(fragment)
        return found

    def unsupported(self, answer: str) -> list[str]:
        """Fragments de la réponse introuvables dans la base : du texte inventé."""
        return [fragment for fragment in self.fragments(answer) if fragment not in self.corpus]

    def legal_references(self, answer: str, cited_documents: set[str]) -> tuple[int, int]:
        """(articles cités dans la réponse, dont présents dans le texte d'une fiche citée)."""
        numbers = set(_LEGAL_REFERENCE.findall(answer))
        sources = " ".join(self.fiche_texts.get(document, "") for document in cited_documents)
        return len(numbers), len(numbers & set(_LEGAL_REFERENCE.findall(sources)))


def facts_found(facts: list[str], text: str) -> int:
    """Nombre de faits attendus présents dans le texte (« a|b » : l'un des deux suffit)."""
    plain = normalize(text).replace("\n", " ")
    return sum(any(normalize(option) in plain for option in fact.split("|")) for fact in facts)


@dataclass(frozen=True)
class QuestionResult:
    expected: list[str]
    rank: int | None  # rang de la première fiche attendue (None : absente des documents trouvés)
    relevant_in_top_k: int  # fiches attendues parmi les K premiers documents
    ndcg: float
    best_score: float
    cited_documents: list[str]
    context_precision: float | None  # None : aucune source (rien trouvé)
    facts: int
    facts_in_context: int
    facts_in_answer: int
    fragments: int
    unsupported: list[str]
    legal_references: int
    legal_references_found: int
    words: int
    latency_ms: float
    error: str | None
    # La question réécrite (et complétée si c'est une relance) contient un mot du domaine ou un sujet
    # propre à la route : le filtre du domaine la laisse passer
    in_vocabulary: bool

    @property
    def refused(self) -> bool:
        return not self.cited_documents

    @property
    def correct(self) -> bool:
        """La réponse cite une fiche attendue, ou dit « rien trouvé » si la réponse n'est pas dans la base."""
        return bool(set(self.cited_documents) & set(self.expected)) if self.expected else self.refused

    @property
    def correct_strict(self) -> bool:
        """Plus exigeant : la réponse s'appuie d'abord sur une fiche attendue (la première citée).

        `correct` accepte une réponse qui cite la bonne fiche n'importe où, même après une fiche
        voisine qui ne répond pas ; c'est pourtant la première fiche qui donne le début de la réponse.
        """
        if not self.expected:
            return self.refused
        return bool(self.cited_documents) and self.cited_documents[0] in self.expected


def ndcg_at_k(ranking: list[str], expected: list[str], k: int = K) -> float:
    gains = sum(1 / math.log2(position + 1) for position, doc in enumerate(ranking[:k], 1) if doc in expected)
    ideal = sum(1 / math.log2(position + 1) for position in range(1, min(len(expected), k) + 1))
    return gains / ideal if ideal else 0.0


def score_question(engine: RagEngine, checker: AnswerChecker, item: dict) -> QuestionResult:
    history = item.get("history", [])
    expected = item["expected"]
    facts = item.get("facts", [])
    query = build_search_query(item["question"], history)
    rewritten = engine.rewriter.rewrite(query)
    ranking, best_score = document_ranking(engine, query)
    started = time.perf_counter()
    error = None
    try:
        result = engine.answer(item["question"], previous_questions=history)
        answer, sources = result.answer, result.sources
    except Exception as exc:  # une erreur compte dans le taux d'erreur au lieu d'arrêter la mesure
        answer, sources, error = "", [], repr(exc)
    latency_ms = (time.perf_counter() - started) * 1000
    cited = list(dict.fromkeys(source.passage.document_id for source in sources))
    body = answer.split("\n\n> ")[0]  # sans l'avertissement final
    references, references_found = checker.legal_references(body, set(cited))
    return QuestionResult(
        expected=expected,
        rank=next((position for position, doc in enumerate(ranking, 1) if doc in expected), None),
        relevant_in_top_k=sum(doc in expected for doc in ranking[:K]),
        ndcg=ndcg_at_k(ranking, expected),
        best_score=best_score,
        cited_documents=cited,
        context_precision=(
            sum(source.passage.document_id in expected for source in sources) / len(sources) if sources else None
        ),
        facts=len(facts),
        facts_in_context=facts_found(facts, "\n".join(source.passage.text for source in sources)),
        facts_in_answer=facts_found(facts, answer) if sources else 0,
        fragments=len(checker.fragments(body)) if sources else 0,
        unsupported=checker.unsupported(body) if sources else [],
        legal_references=references,
        legal_references_found=references_found,
        words=len(to_plain_text(body).split()) if sources else 0,
        latency_ms=latency_ms,
        error=error,
        in_vocabulary=is_in_domain(rewritten) or analyze_question(rewritten).is_road_question,
    )


def _mean(values: list[float]) -> float | None:
    return statistics.fmean(values) if values else None


def _percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, math.ceil(share * len(ordered)) - 1)]


def answer_f1(results: list[QuestionResult]) -> float:
    """F1 des réponses : moyenne harmonique de la précision et du rappel.

    Une réponse est bonne si la première fiche citée est attendue.
    - précision : bonnes réponses / réponses données (répondre à une question hors base la baisse) ;
    - rappel : bonnes réponses / questions du domaine (refuser à tort le baisse).
    """
    good = sum(bool(r.expected) and r.correct_strict for r in results)
    given = sum(not r.refused for r in results)
    domain = sum(bool(r.expected) for r in results)
    return 2 * good / (given + domain) if given + domain else 0.0


def summarize(results: list[QuestionResult], min_score: float) -> dict:
    """Toutes les mesures d'un jeu, en nombres (pour l'affichage et l'enregistrement JSON)."""
    domain = [r for r in results if r.expected]
    absent = [r for r in results if not r.expected]
    answered = [r for r in domain if not r.refused]
    with_facts = [r for r in domain if r.facts]
    total = len(domain)
    fragments = sum(r.fragments for r in results)
    unsupported = sum(len(r.unsupported) for r in results)
    latencies = [r.latency_ms for r in results]
    scores = sorted(r.best_score for r in domain)
    absent_scores = [r.best_score for r in absent]
    return {
        "questions": len(results),
        "domain": total,
        "absent": len(absent),
        "hit_at_1": sum(r.rank == 1 for r in domain) / total,
        "hit_at_5": sum(r.rank is not None and r.rank <= K for r in domain) / total,
        "precision_at_5": _mean([r.relevant_in_top_k / K for r in domain]),
        "recall_at_5": _mean([r.relevant_in_top_k / len(r.expected) for r in domain]),
        "mrr": sum(1 / r.rank for r in domain if r.rank) / total,
        "ndcg_at_5": _mean([r.ndcg for r in domain]),
        "correct": sum(r.correct for r in results),
        "correct_strict": sum(r.correct_strict for r in results),
        "answer_f1": answer_f1(results),
        "context_precision": _mean([r.context_precision for r in answered if r.context_precision is not None]),
        "context_recall": _mean([r.facts_in_context / r.facts for r in with_facts]),
        "fact_coverage": _mean([r.facts_in_answer / r.facts for r in with_facts]),
        "questions_with_facts": len(with_facts),
        "faithfulness": (fragments - unsupported) / fragments if fragments else None,
        "hallucinated_answers": sum(bool(r.unsupported) for r in results),
        "legal_references": sum(r.legal_references for r in results),
        "legal_references_found": sum(r.legal_references_found for r in results),
        "off_topic_answers": sum(not set(r.cited_documents) & set(r.expected) for r in answered),
        "false_refusals": sum(r.refused for r in domain),
        "correct_refusals": sum(r.refused for r in absent),
        "words_mean": _mean([r.words for r in answered]),
        "words_median": statistics.median([r.words for r in answered]) if answered else None,
        "latency_mean_ms": _mean(latencies),
        "latency_p95_ms": _percentile(latencies, 0.95),
        "errors": sum(r.error is not None for r in results),
        "cache_hit_rate": None,  # aucun cache de réponses dans l'AI Engine
        "best_score_min": scores[0],
        "best_score_median": scores[total // 2],
        "absent_best_score_max": max(absent_scores, default=0.0),
        "threshold": threshold_effect(scores, absent_scores, min_score),
        "vocabulary_rejects_domain": sum(not r.in_vocabulary for r in domain),
        "vocabulary_rejects_absent": sum(not r.in_vocabulary for r in absent),
    }


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value:.0%}"


def print_summary(name: str, m: dict) -> None:
    print(f"\n[{name}] {m['questions']} questions : {m['domain']} du domaine, {m['absent']} hors base")
    print(
        f"  Recherche    hit@1 {_pct(m['hit_at_1'])}   hit@5 {_pct(m['hit_at_5'])}   P@5 {m['precision_at_5']:.2f}   "
        f"R@5 {m['recall_at_5']:.2f}   MRR {m['mrr']:.2f}   NDCG@5 {m['ndcg_at_5']:.2f}"
    )
    print(
        f"  Réponse      correctes {m['correct']}/{m['questions']} ({m['correct'] / m['questions']:.0%}), "
        f"dont la première fiche citée est attendue {m['correct_strict']}/{m['questions']}   F1 {m['answer_f1']:.3f}   "
        f"précision du contexte {_pct(m['context_precision'])}   rappel du contexte {_pct(m['context_recall'])}   "
        f"couverture des faits {_pct(m['fact_coverage'])} ({m['questions_with_facts']} questions annotées)"
    )
    print(
        f"               fidélité {_pct(m['faithfulness'])}   longueur {m['words_mean'] or 0:.0f} mots en moyenne "
        f"(médiane {m['words_median'] or 0:.0f})"
    )
    print(
        f"  Fiabilité    réponses avec texte introuvable {m['hallucinated_answers']}   "
        f"articles de loi vérifiés {m['legal_references_found']}/{m['legal_references']}   "
        f"réponses hors sujet {m['off_topic_answers']}/{m['domain']}   "
        f"refus corrects {m['correct_refusals']}/{m['absent']}   refus à tort {m['false_refusals']}/{m['domain']}"
    )
    print(
        f"  Performance  temps moyen {m['latency_mean_ms']:.1f} ms   P95 {m['latency_p95_ms']:.1f} ms   "
        f"erreurs {m['errors']}/{m['questions']}   cache : sans objet (aucun cache de réponses)"
    )
    print(
        f"  Scores       meilleur score du domaine : min {m['best_score_min']:.2f}, médiane "
        f"{m['best_score_median']:.2f} ; hors base : max {m['absent_best_score_max']:.2f} ; {m['threshold']}"
    )
    print(
        f"  Vocabulaire du domaine : domaine rejeté {m['vocabulary_rejects_domain']}/{m['domain']}, "
        f"hors base rejeté {m['vocabulary_rejects_absent']}/{m['absent']}"
    )


def print_details(item: dict, result: QuestionResult) -> None:
    rank = (result.rank or ">") if result.expected else "-"
    history = item.get("history", [])
    question = item["question"] + (f"  (après : {history[-1]})" if history else "")
    facts = f"{result.facts_in_answer}/{result.facts}" if result.facts else "-"
    print(
        f"{rank:>4}  {result.best_score:5.2f}  {'ok' if result.correct else 'NON':<4} {facts:>4} {result.words:>4}  "
        f"{'/'.join(result.expected) or '(aucun)':<12} {'/'.join(result.cited_documents) or '(rien)':<14} {question}"
    )
    for fragment in result.unsupported:
        print(f"{'':>10}introuvable : {fragment[:100]}")


def threshold_effect(in_domain: list[float], absent: list[float], threshold: float) -> str:
    rejected = sum(score < threshold for score in in_domain)
    accepted = sum(score >= threshold for score in absent)
    return f"seuil {threshold} : domaine rejeté {rejected}/{len(in_domain)}, hors base accepté {accepted}/{len(absent)}"


def evaluate(engine: RagEngine, checker: AnswerChecker, name: str, questions: list[dict], details: bool) -> dict:
    if details:
        print(f"\n{'rang':>4}  {'score':>5}  rép. fait mots  {'attendu':<12} {'cité':<14} question")
    results = []
    for item in questions:
        results.append(score_question(engine, checker, item))
        if details:
            print_details(item, results[-1])
    metrics = summarize(results, engine.min_score)
    print_summary(name, metrics)
    return {
        "metrics": metrics,
        "questions": [{"question": q["question"], **asdict(r)} for q, r in zip(questions, results, strict=True)],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Évalue l'AI Engine sur les jeux de questions annotées.")
    parser.add_argument("sets", nargs="*", metavar="jeu", help="dev, test et/ou test2 (par défaut : les trois)")
    parser.add_argument("-v", "--details", action="store_true", help="affiche le résultat de chaque question")
    parser.add_argument("--json", type=Path, metavar="FICHIER", help="enregistre les mesures dans ce fichier")
    args = parser.parse_args()
    if unknown := set(args.sets) - set(QUESTION_SETS):
        parser.error(f"jeu inconnu : {', '.join(sorted(unknown))} (choix : {', '.join(QUESTION_SETS)})")

    # Sans modèle de langage, même si Claude ou Ollama est configuré : on mesure la réponse
    # extractive ; un modèle donnerait des résultats qui varient d'une exécution à l'autre, et des
    # appels payants avec Claude
    engine = create_engine(get_settings().model_copy(update={"llm_api_key": None, "ollama_url": None}))
    checker = AnswerChecker(engine)
    print(f"Index : {len(engine.index)} passages")
    engine.answer("Quel est l'âge minimum pour le permis ?")  # premier appel (mise en route) hors mesure
    report = {
        name: evaluate(engine, checker, name, load_questions(QUESTION_SETS[name]), args.details)
        for name in args.sets or QUESTION_SETS
    }
    if args.json:
        args.json.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\nMesures enregistrées dans {args.json}")


if __name__ == "__main__":
    main()
