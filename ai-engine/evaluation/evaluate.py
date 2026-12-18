"""Évaluation de la recherche sur un jeu de questions annotées (evaluation/questions.jsonl).

Pour chaque question, le fichier indique la ou les fiches qui contiennent la réponse
(liste vide : question hors sujet, le chatbot doit répondre qu'il n'a rien trouvé).
Mesures, au niveau des documents :
- hit@1 et hit@5 : la bonne fiche est-elle 1re, ou parmi les 5 premiers documents ?
- MRR : moyenne de 1/rang de la bonne fiche (1 = toujours première) ;
- les scores du meilleur passage, pour choisir le seuil RAG_MIN_SCORE qui sépare
  les questions du domaine des questions hors sujet.

Lancement (depuis ai-engine/), avec le vrai modèle :
    python -m evaluation.evaluate
"""

import json
from pathlib import Path

from rag.engine import RagEngine, create_engine

QUESTIONS_FILE = Path(__file__).with_name("questions.jsonl")
# Assez de passages pour classer une vingtaine de documents distincts
SEARCH_DEPTH = 60


def document_ranking(engine: RagEngine, question: str) -> tuple[list[str], float]:
    """Documents dans l'ordre de leur meilleur passage, et score du meilleur passage."""
    results = engine.retrieve(question, SEARCH_DEPTH)
    ranking: list[str] = []
    for item in results:
        if item.passage.document_id not in ranking:
            ranking.append(item.passage.document_id)
    return ranking, (results[0].score if results else 0.0)


def main() -> None:
    engine = create_engine()
    questions = [json.loads(line) for line in QUESTIONS_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
    in_domain_scores, off_topic_scores, reciprocal_ranks = [], [], []
    hits_at_1 = hits_at_5 = 0

    print(f"{'rang':>4}  {'score':>5}  {'attendu':<8} {'1er':<10} question")
    for item in questions:
        ranking, best_score = document_ranking(engine, item["question"])
        expected = item["expected"]
        if not expected:
            off_topic_scores.append(best_score)
            print(f"{'-':>4}  {best_score:5.2f}  {'(aucun)':<8} {ranking[0]:<10} {item['question']}")
            continue
        rank = next((position for position, doc in enumerate(ranking, 1) if doc in expected), None)
        in_domain_scores.append(best_score)
        reciprocal_ranks.append(1 / rank if rank else 0.0)
        hits_at_1 += rank == 1
        hits_at_5 += rank is not None and rank <= 5
        print(f"{rank or '>':>4}  {best_score:5.2f}  {'/'.join(expected):<8} {ranking[0]:<10} {item['question']}")

    total = len(in_domain_scores)
    print(f"\n{total} questions du domaine, {len(off_topic_scores)} hors sujet — index : {len(engine.index)} passages")
    mrr = sum(reciprocal_ranks) / total
    print(f"hit@1 = {hits_at_1 / total:.0%}   hit@5 = {hits_at_5 / total:.0%}   MRR = {mrr:.2f}")
    print(
        f"meilleur score — domaine : min {min(in_domain_scores):.2f}, médiane "
        f"{sorted(in_domain_scores)[total // 2]:.2f} ; hors sujet : max {max(off_topic_scores):.2f}"
    )
    rejected = sum(score < engine.min_score for score in in_domain_scores)
    accepted = sum(score >= engine.min_score for score in off_topic_scores)
    print(
        f"seuil actuel RAG_MIN_SCORE = {engine.min_score} : {rejected} question(s) du domaine rejetée(s), "
        f"{accepted} question(s) hors sujet acceptée(s)"
    )


if __name__ == "__main__":
    main()
