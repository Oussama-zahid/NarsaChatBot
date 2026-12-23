"""Métriques RAGAS des réponses rédigées par le modèle local.

Quatre métriques de RAGAS (https://docs.ragas.io), de 0 à 1 :
- faithfulness (fidélité) : part des affirmations de la réponse que les passages transmis au modèle
  confirment ;
- answer_relevancy (pertinence) : proximité entre la question posée et la question que le juge
  devine en ne lisant que la réponse ;
- context_precision : part des fiches transmises au modèle qui sont des fiches attendues ;
- context_recall : part des fiches attendues qui lui sont transmises.

Les deux premières demandent un modèle juge : ici qwen3:8b, le modèle qui a aussi rédigé les
réponses, faute de budget pour un autre. Il peut donc être indulgent. D'où deux repères mesurés à
chaque fois : la fidélité des mêmes réponses jugées avec les passages d'une AUTRE question (un juge
utile la met près de 0), et la proximité moyenne de deux questions sans rapport (le zéro réel de la
pertinence). Les deux dernières comparent les fiches trouvées aux fiches annotées, sans juge.

Lancement, après `compare_modes local`, qui enregistre les réponses à juger (20 s par question) :
    docker compose --profile evaluation run --rm evaluation python -m evaluation.ragas_eval [jeu ...]

Résultats commentés : evaluation/README.md.
"""

import argparse
import asyncio
import json
import math
import statistics
import sys
import urllib.request

from ragas import SingleTurnSample
from ragas.embeddings.base import BaseRagasEmbedding
from ragas.llms.base import InstructorBaseRagasLLM
from ragas.metrics import IDBasedContextPrecision, IDBasedContextRecall
from ragas.metrics.collections import AnswerRelevancy, Faithfulness

from config import get_settings
from evaluation.compare_modes import ANSWER_FILES, RESULTS_DIR
from evaluation.evaluate import QUESTION_SETS
from rag.embedder import Embedder, create_embedder
from rag.engine import build_search_query
from rag.generator import OLLAMA_KEEP_ALIVE, OLLAMA_OPTIONS

RAGAS_FILE = RESULTS_DIR / "ragas.json"
JUDGE_TIMEOUT = 120.0
# Réponses rejugées avec les passages d'une autre question, pour vérifier que le juge sait dire non
CONTROL_SIZE = 10


class OllamaJudge(InstructorBaseRagasLLM):
    """Modèle juge servi par Ollama, avec son API native.

    L'API compatible OpenAI ne permet pas de choisir la taille du contexte (4 096 tokens par
    défaut) : les passages seraient tronqués, et Ollama rechargerait le modèle du chatbot.
    """

    def __init__(self, base_url: str, model: str):
        self.url = base_url.rstrip("/") + "/api/chat"
        self.model = model

    def generate(self, prompt, response_model):
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "format": response_model.model_json_schema(),  # Ollama contraint le texte à ce schéma
            "stream": False,
            "think": False,
            "keep_alive": OLLAMA_KEEP_ALIVE,
            "options": {**OLLAMA_OPTIONS, "temperature": 0, "num_predict": 3072},
        }
        request = urllib.request.Request(
            self.url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(request, timeout=JUDGE_TIMEOUT) as response:
            return response_model.model_validate_json(json.load(response)["message"]["content"])

    async def agenerate(self, prompt, response_model):
        return self.generate(prompt, response_model)  # un seul GPU : rien à gagner à paralléliser


class QuestionEmbedding(BaseRagasEmbedding):
    """Le modèle d'embeddings du chatbot (multilingue : la question peut être en arabe)."""

    def __init__(self, embedder: Embedder):
        super().__init__()
        self.embedder = embedder

    def embed_text(self, text, **kwargs):
        return self.embedder.embed_query(text).tolist()

    async def aembed_text(self, text, **kwargs):
        return self.embed_text(text)


def asked(row: dict) -> str:
    """La question, précédée de la précédente si c'est une relance (« Et en ville ? »)."""
    return build_search_query(row["question"], row["history"])


async def score_rows(rows: list[dict], judge: OllamaJudge, embedding: QuestionEmbedding) -> list[dict]:
    faithfulness = Faithfulness(llm=judge)
    # Juge déterministe (température 0) : une seule question devinée, trois seraient identiques
    relevancy = AnswerRelevancy(llm=judge, embeddings=embedding, strictness=1)
    precision, recall = IDBasedContextPrecision(), IDBasedContextRecall()
    scored = []
    for position, row in enumerate(rows, 1):
        found = row["context_docs"]
        sample = SingleTurnSample(retrieved_context_ids=found, reference_context_ids=row["expected"])
        scores = {
            "context_precision": await precision.single_turn_ascore(sample) if found else None,
            "context_recall": await recall.single_turn_ascore(sample),
        }
        # Sans rédaction (refus, ou extraits exacts des fiches), il n'y a rien à faire juger
        if row["docs"] and row["mode"] == "generative":
            scores["faithfulness"] = await judged(
                faithfulness.ascore(
                    user_input=asked(row), response=row["first_read"], retrieved_contexts=row["contexts"]
                )
            )
            scores["answer_relevancy"] = await judged(
                relevancy.ascore(user_input=asked(row), response=row["first_read"])
            )
        shown = "  ".join(f"{name} {value:.2f}" for name, value in scores.items() if value is not None)
        print(f"{position:>3}/{len(rows)}  {shown}  {row['question'][:70]}", flush=True)
        scored.append({"question": row["question"], "expected": row["expected"], "contexts": found, **scores})
    return scored


async def judged(score) -> float | None:
    """Le score, ou None si le juge n'a pas répondu dans le format demandé."""
    try:
        value = float((await score).value)
    except (OSError, ValueError, KeyError) as error:
        print(f"     non jugé : {error!r}"[:200], file=sys.stderr)
        return None
    return None if math.isnan(value) else value


async def control_faithfulness(rows: list[dict], judge: OllamaJudge) -> list[float]:
    """Fidélité des réponses jugées avec les passages d'une question sans rapport : attendue près de 0."""
    drafted = [row for row in rows if row["docs"] and row["mode"] == "generative"]
    metric, scores = Faithfulness(llm=judge), []
    for position, row in enumerate(drafted[:CONTROL_SIZE]):
        others = [other for other in drafted[position + 1 :] + drafted[:position] if unrelated(row, other)]
        if others:
            score = metric.ascore(
                user_input=asked(row), response=row["first_read"], retrieved_contexts=others[0]["contexts"]
            )
            scores.append(await judged(score))
    return [score for score in scores if score is not None]


def unrelated(row: dict, other: dict) -> bool:
    return not {*row["context_docs"], *row["expected"]} & {*other["context_docs"], *other["expected"]}


def unrelated_similarity(rows: list[dict], embedding: QuestionEmbedding) -> float:
    """Proximité moyenne de deux questions sans rapport : la pertinence d'une réponse à côté."""
    vectors = [embedding.embedder.embed_query(asked(row)) for row in rows]
    return statistics.fmean(
        float(vectors[i] @ vectors[j])
        for i in range(len(rows))
        for j in range(i + 1, len(rows))
        if unrelated(rows[i], rows[j])
    )


def mean_of(scored: list[dict], name: str) -> dict:
    values = [row[name] for row in scored if row.get(name) is not None]
    return {"mean": round(statistics.fmean(values), 3) if values else None, "questions": len(values)}


async def evaluate_set(rows: list[dict], judge: OllamaJudge, embedding: QuestionEmbedding) -> dict:
    domain = [row for row in rows if row["expected"]]  # une question hors base n'a pas de fiche attendue
    scored = await score_rows(domain, judge, embedding)
    metrics = {
        name: mean_of(scored, name)
        for name in ("faithfulness", "answer_relevancy", "context_precision", "context_recall")
    }
    control = await control_faithfulness(domain, judge)
    metrics["control_faithfulness"] = {
        "mean": round(statistics.fmean(control), 3) if control else None,
        "questions": len(control),
    }
    metrics["control_relevancy"] = {
        "mean": round(unrelated_similarity(domain, embedding), 3),
        "questions": len(domain),
    }
    return {"metrics": metrics, "questions": scored}


def main() -> None:
    parser = argparse.ArgumentParser(description="Métriques RAGAS des réponses rédigées par le modèle local.")
    parser.add_argument("sets", nargs="*", default=["test2"], metavar="jeu", help="dev, test, test2 (défaut : test2)")
    parser.add_argument("--limit", type=int, help="seulement les premières questions de chaque jeu (essai)")
    args = parser.parse_args()
    if unknown := set(args.sets) - set(QUESTION_SETS):
        parser.error(f"jeu inconnu : {', '.join(sorted(unknown))} (choix : {', '.join(QUESTION_SETS)})")
    settings = get_settings()
    if settings.ollama_url is None:
        sys.exit("Le juge a besoin d'Ollama : renseigner OLLAMA_URL")
    if not ANSWER_FILES["local"].exists():
        sys.exit("Aucune réponse à juger : lancer d'abord « python -m evaluation.compare_modes local »")

    answers = json.loads(ANSWER_FILES["local"].read_text(encoding="utf-8"))
    judge = OllamaJudge(settings.ollama_url, settings.ollama_model)
    embedding = QuestionEmbedding(create_embedder(settings))
    report = {"judge": settings.ollama_model, "sets": {}}
    for name in args.sets:
        rows = [row for row in answers if row["set"] == name][: args.limit]
        report["sets"][name] = asyncio.run(evaluate_set(rows, judge, embedding))
        print(f"=== {name}")
        for metric, value in report["sets"][name]["metrics"].items():
            print(f"  {metric:<21} {value['mean']}  ({value['questions']} questions)")
    RAGAS_FILE.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
