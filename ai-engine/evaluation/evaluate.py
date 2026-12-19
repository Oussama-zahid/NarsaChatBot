"""Évaluation de la recherche sur des jeux de questions annotées.

Chaque ligne indique la ou les fiches qui contiennent la réponse (liste vide : question hors
sujet, le chatbot doit répondre qu'il n'a rien trouvé) et, pour une relance, les questions
précédentes (`history`). Deux jeux :
- dev  (questions.jsonl)      : sert à régler le système (passages, seuil, fusion…) ;
- test (questions_test.jsonl) : jamais utilisé pour régler, seulement pour vérifier qu'une
  amélioration se généralise à des questions que le réglage n'a pas vues.

Mesures :
- hit@1, hit@5, MRR : rang de la bonne fiche parmi les documents trouvés (questions du domaine) ;
- réponses correctes : la réponse renvoyée en mode extractif cite la bonne fiche, ou répond « rien
  trouvé » à une question hors sujet : ce que voit l'utilisateur quand Claude n'est pas configuré ;
- scores du meilleur passage, pour choisir le seuil RAG_MIN_SCORE ;
- effet de la règle du vocabulaire du domaine (RAG_DOMAIN_FILTER, nlp/text.py).

Lancement (depuis ai-engine/), avec le vrai modèle :
    python -m evaluation.evaluate            # les deux jeux, résumé
    python -m evaluation.evaluate test -v    # un jeu, question par question
"""

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from config import get_settings
from nlp.text import is_in_domain
from rag.engine import RagEngine, build_search_query, create_engine

EVALUATION_DIR = Path(__file__).parent
QUESTION_SETS = {"dev": EVALUATION_DIR / "questions.jsonl", "test": EVALUATION_DIR / "questions_test.jsonl"}
# Assez de passages pour classer une vingtaine de documents distincts
SEARCH_DEPTH = 60


def load_questions(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def document_ranking(engine: RagEngine, query: str) -> tuple[list[str], float]:
    """Documents dans l'ordre de leur meilleur passage, et score du meilleur passage."""
    results = engine.retrieve(query, SEARCH_DEPTH)
    ranking: list[str] = []
    for item in results:
        if item.passage.document_id not in ranking:
            ranking.append(item.passage.document_id)
    return ranking, (results[0].score if results else 0.0)


@dataclass(frozen=True)
class QuestionResult:
    expected: list[str]
    rank: int | None  # rang de la bonne fiche (None : absente des documents trouvés)
    best_score: float
    correct: bool  # la réponse renvoyée cite la bonne fiche, ou dit « rien trouvé » si hors sujet
    first_cited: str
    in_vocabulary: bool  # la question (complétée si c'est une relance) contient un mot du domaine


def score_question(engine: RagEngine, item: dict) -> QuestionResult:
    history = item.get("history", [])
    expected = item["expected"]
    query = build_search_query(item["question"], history)
    ranking, best_score = document_ranking(engine, query)
    cited = [
        source.passage.document_id for source in engine.answer(item["question"], previous_questions=history).sources
    ]
    rank = next((position for position, doc in enumerate(ranking, 1) if doc in expected), None)
    correct = bool(set(cited) & set(expected)) if expected else not cited
    return QuestionResult(expected, rank, best_score, correct, cited[0] if cited else "(rien)", is_in_domain(query))


def print_details(item: dict, result: QuestionResult) -> None:
    rank = (result.rank or ">") if result.expected else "-"
    history = item.get("history", [])
    question = item["question"] + (f"  (après : {history[-1]})" if history else "")
    print(
        f"{rank:>4}  {result.best_score:5.2f}  {'ok' if result.correct else 'NON':<4}  "
        f"{'/'.join(result.expected) or '(aucun)':<12} {result.first_cited:<14} {question}"
    )


def print_summary(name: str, results: list[QuestionResult], min_score: float) -> None:
    in_domain = [r for r in results if r.expected]
    off_topic = [r.best_score for r in results if not r.expected]
    scores = sorted(r.best_score for r in in_domain)
    total, correct = len(in_domain), sum(r.correct for r in results)
    mrr = sum(1 / r.rank for r in in_domain if r.rank) / total
    hits_at_1 = sum(r.rank == 1 for r in in_domain) / total
    hits_at_5 = sum(r.rank is not None and r.rank <= 5 for r in in_domain) / total
    print(f"\n[{name}] {total} questions du domaine, {len(off_topic)} hors sujet")
    print(
        f"  hit@1 = {hits_at_1:.0%}   hit@5 = {hits_at_5:.0%}   MRR = {mrr:.2f}   "
        f"réponses correctes = {correct}/{len(results)} ({correct / len(results):.0%})"
    )
    print(
        f"  meilleur score — domaine : min {scores[0]:.2f}, médiane {scores[total // 2]:.2f} ; "
        f"hors sujet : max {max(off_topic, default=0):.2f}"
    )
    print(f"  seuil RAG_MIN_SCORE = {min_score} : {threshold_effect(scores, off_topic, min_score)}")
    rejected = sum(not r.in_vocabulary for r in in_domain)
    caught = sum(not r.in_vocabulary for r in results if not r.expected)
    print(f"  vocabulaire du domaine : domaine rejeté {rejected}/{total}, hors sujet rejeté {caught}/{len(off_topic)}")


def print_thresholds(results: list[QuestionResult]) -> None:
    """Effet de chaque seuil possible, pour choisir RAG_MIN_SCORE."""
    in_domain = [r.best_score for r in results if r.expected]
    off_topic = [r.best_score for r in results if not r.expected]
    if not off_topic:
        return
    low, high = min(in_domain + off_topic), max(off_topic)
    print("  autres seuils possibles :")
    for step in range(int((high - low) * 100) + 2):
        threshold = round(low + step / 100, 2)
        print(f"    {threshold:.2f} : {threshold_effect(in_domain, off_topic, threshold)}")


def threshold_effect(in_domain: list[float], off_topic: list[float], threshold: float) -> str:
    rejected = sum(score < threshold for score in in_domain)
    accepted = sum(score >= threshold for score in off_topic)
    return f"domaine rejeté {rejected}/{len(in_domain)}, hors sujet accepté {accepted}/{len(off_topic)}"


def evaluate(engine: RagEngine, name: str, questions: list[dict], details: bool) -> None:
    if details:
        print(f"\n{'rang':>4}  {'score':>5}  rép.  {'attendu':<12} {'cité en 1er':<14} question")
    results = []
    for item in questions:
        results.append(score_question(engine, item))
        if details:
            print_details(item, results[-1])
    print_summary(name, results, engine.min_score)
    if details:
        print_thresholds(results)


def main() -> None:
    parser = argparse.ArgumentParser(description="Évalue la recherche de l'AI Engine.")
    parser.add_argument("sets", nargs="*", metavar="jeu", help="dev et/ou test (par défaut : les deux)")
    parser.add_argument("-v", "--details", action="store_true", help="affiche le résultat de chaque question")
    args = parser.parse_args()
    if unknown := set(args.sets) - set(QUESTION_SETS):
        parser.error(f"jeu inconnu : {', '.join(sorted(unknown))} (choix : {', '.join(QUESTION_SETS)})")

    # Sans Claude, même si une clé est configurée : on mesure la recherche, et 128 appels
    # payants donneraient en plus des résultats qui varient d'une exécution à l'autre
    engine = create_engine(get_settings().model_copy(update={"llm_api_key": None}))
    print(f"Index : {len(engine.index)} passages")
    for name in args.sets or QUESTION_SETS:
        evaluate(engine, name, load_questions(QUESTION_SETS[name]), args.details)


if __name__ == "__main__":
    main()
