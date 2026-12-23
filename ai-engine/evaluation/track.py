"""Suivi des expériences avec MLflow : une exécution (« run ») par réglage ou par version.

Chaque lancement rejoue l'évaluation déterministe (`evaluate.py`, quelques secondes) avec les
réglages en cours, puis enregistre dans MLflow les paramètres, toutes les mesures et le détail
question par question. Un réglage se change par sa variable d'environnement (voir config.py) :

    docker compose --profile evaluation run --rm evaluation python -m evaluation.track reference
    docker compose --profile evaluation run --rm -e RAG_MIN_SCORE=0.84 evaluation \
        python -m evaluation.track seuil-0.84

`--local-model` ajoute les dernières mesures du modèle local (compare_modes et ragas_eval).
Le serveur MLflow démarre avec la première commande. Consulter et comparer : http://localhost:5000
"""

import argparse
import json

import mlflow

from config import APP_VERSION, Settings, get_settings
from evaluation.compare_modes import ANSWER_FILES, measure
from evaluation.evaluate import QUESTION_SETS, AnswerChecker, evaluate, load_questions
from evaluation.ragas_eval import RAGAS_FILE
from nlp.chunking import DEFAULT_MAX_WORDS
from rag.engine import RagEngine, create_engine

EXPERIMENT = "NARSA Chatbot - RAG"


def parameters(settings: Settings, engine: RagEngine) -> dict:
    return {
        "version": APP_VERSION,
        "embedding_model": settings.embedding_model,
        "vector_index": "FAISS IndexFlatIP",
        "passages": len(engine.index),
        "passage_max_words": DEFAULT_MAX_WORDS,
        "rag_min_score": settings.rag_min_score,
        "rag_domain_filter": settings.rag_domain_filter,
    }


def log_numbers(prefix: str, values: dict) -> None:
    """Les nombres seulement ; « dev/hit_at_1 » : MLflow regroupe les graphiques par préfixe."""
    mlflow.log_metrics({f"{prefix}/{name}": value for name, value in values.items() if isinstance(value, int | float)})


def log_local_model(settings: Settings) -> None:
    """Mesures du modèle local, enregistrées par compare_modes et ragas_eval (plus longues à refaire)."""
    answers = json.loads(ANSWER_FILES["local"].read_text(encoding="utf-8"))
    mlflow.log_param("answer_model", settings.ollama_model)
    for name in dict.fromkeys(row["set"] for row in answers):
        log_numbers(f"{name}_local", measure([row for row in answers if row["set"] == name]))
    mlflow.log_artifact(str(ANSWER_FILES["local"]))
    ragas = json.loads(RAGAS_FILE.read_text(encoding="utf-8"))
    mlflow.log_param("ragas_judge", ragas["judge"])
    for name, result in ragas["sets"].items():
        log_numbers(f"{name}_ragas", {metric: value["mean"] for metric, value in result["metrics"].items()})
    mlflow.log_artifact(str(RAGAS_FILE))


def main() -> None:
    parser = argparse.ArgumentParser(description="Évalue le réglage en cours et l'enregistre dans MLflow.")
    parser.add_argument("name", help="nom de l'exécution dans MLflow (« reference », « seuil-0.84 »…)")
    parser.add_argument("--local-model", action="store_true", help="ajoute les mesures du modèle local et RAGAS")
    args = parser.parse_args()

    settings = get_settings()
    # Comme evaluate.py : la réponse extractive, déterministe, donc comparable d'un réglage à l'autre
    engine = create_engine(settings.model_copy(update={"llm_api_key": None, "ollama_url": None}))
    checker = AnswerChecker(engine)
    engine.answer("Quel est l'âge minimum pour le permis ?")  # mise en route, hors mesure
    report = {
        name: evaluate(engine, checker, name, load_questions(path), details=False)
        for name, path in QUESTION_SETS.items()
    }

    mlflow.set_experiment(EXPERIMENT)  # serveur : MLFLOW_TRACKING_URI, défini dans docker-compose.yml
    with mlflow.start_run(run_name=args.name):
        mlflow.log_params(parameters(settings, engine))
        for name, result in report.items():
            log_numbers(name, result["metrics"])
        mlflow.log_dict(report, "evaluation.json")
        if args.local_model:
            log_local_model(settings)
    print(f"\nExécution « {args.name} » enregistrée dans MLflow")


if __name__ == "__main__":
    main()
