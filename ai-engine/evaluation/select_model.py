"""Entraînement continu (CT) : comparer les modèles de recherche, valider et garder le meilleur.

Aucun poids n'est entraîné ici. Un modèle d'embeddings déjà entraîné transforme les fiches en
index ; « le modèle » du chatbot est donc un modèle d'embeddings, son seuil et l'index construit :

1. chaque candidat répond au jeu dev, et devient une exécution (« run ») MLflow ;
2. le meilleur F1 l'emporte (`answer_f1`, evaluate.py) ; à égalité, le seuil le plus bas, qui
   refuse le moins de questions ;
3. il doit ensuite réussir le jeu test2, jamais utilisé pour choisir ;
4. s'il est validé, son index et ses réglages sont écrits dans selected/ : config.py les lit, et
   l'image Docker les embarque. Sinon le script échoue (code 1) et la CI s'arrête avant le
   déploiement.

Lancement (voir README.md) :
    docker compose --profile evaluation run --rm evaluation python -m evaluation.select_model
Les exécutions vont au serveur MLFLOW_TRACKING_URI, ou dans une base SQLite dans la CI.
"""

import json
import os
import sys

from config import MODEL_FILE, SELECTED_DIR, Settings, get_settings
from evaluation.evaluate import EVALUATION_DIR, QUESTION_SETS, AnswerChecker, evaluate, load_questions
from rag.engine import RagEngine, create_engine

EXPERIMENT = "NARSA Chatbot - Sélection du modèle"
WORK_DIR = EVALUATION_DIR / "results" / "selection"

EMBEDDING_FIELDS = (
    "embedding_model",
    "embedding_model_revision",
    "embedding_model_file",
    "embedding_query_prefix",
    "embedding_passage_prefix",
    "embedding_max_tokens",
)
# Modèle d'embeddings et seuils à essayer, dans l'ordre croissant. Les seuils ne se comparent pas
# d'un modèle à l'autre : les scores d'e5 sont tassés vers le haut (voir README.md).
CANDIDATES: dict[str, tuple[dict, tuple[float, ...]]] = {
    "e5-small": ({name: Settings.model_fields[name].default for name in EMBEDDING_FIELDS}, (0.80, 0.84, 0.86)),
    "MiniLM": (
        {
            "embedding_model": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
            "embedding_model_revision": "e8f8c211226b894fcb81acc59f3b34ba3efd5f42",
            "embedding_model_file": "onnx/model_quint8_avx2.onnx",
            "embedding_query_prefix": "",
            "embedding_passage_prefix": "",
            "embedding_max_tokens": 128,
        },
        (0.40, 0.45, 0.50),
    ),
}

# Validation : F1 minimal sur chaque jeu. En dessous, rien n'est déployé. Selon le processeur, le F1 du
# même modèle varie d'environ 0,03 (voir README.md) : les minimums sont placés plus bas que cet écart.
MIN_F1 = {"dev": 0.80, "test2": 0.65}


def rejection_reasons(name: str, metrics: dict) -> list[str]:
    """Pourquoi refuser un modèle sur ce jeu de questions ; liste vide : il est validé."""
    reasons = []
    if metrics["answer_f1"] < MIN_F1[name]:
        reasons.append(f"{name} : F1 de {metrics['answer_f1']:.3f}, minimum {MIN_F1[name]}")
    if metrics["hallucinated_answers"]:
        reasons.append(f"{name} : {metrics['hallucinated_answers']} réponse(s) avec un texte absent des fiches")
    if metrics["errors"]:
        reasons.append(f"{name} : {metrics['errors']} question(s) en erreur")
    return reasons


def model_file(settings: Settings, comment: str) -> str:
    """Les réglages du modèle retenu, au format .env lu par config.py."""
    values = {name: getattr(settings, name) for name in (*EMBEDDING_FIELDS, "rag_min_score")}
    values["embeddings_dir"] = SELECTED_DIR.name
    # json.dumps : guillemets, pour garder l'espace final des préfixes (« query: »)
    lines = [f"{name.upper()}={json.dumps(str(value))}" for name, value in values.items()]
    return "\n".join([f"# {comment}", *lines, ""])


def measure(engine: RagEngine, set_name: str) -> dict:
    questions = load_questions(QUESTION_SETS[set_name])
    return evaluate(engine, AnswerChecker(engine), set_name, questions, details=False)["metrics"]


def main() -> None:
    # Ici plutôt qu'en tête : MLflow n'est installé que pour l'évaluation, pas pour les tests unitaires
    import mlflow

    from evaluation.track import log_numbers, parameters

    mlflow.set_experiment(EXPERIMENT)
    trials = []
    for model_name, (embedding, thresholds) in CANDIDATES.items():
        # Réponse extractive, déterministe : pas de modèle de langage (voir evaluate.py)
        update = {**embedding, "llm_api_key": None, "ollama_url": None, "embeddings_dir": WORK_DIR / model_name}
        settings = get_settings().model_copy(update=update)
        engine = create_engine(settings)
        for threshold in thresholds:
            engine.min_score = threshold
            settings = settings.model_copy(update={"rag_min_score": threshold})
            name = f"{model_name}-seuil-{threshold:.2f}"
            print(f"\n=== {name}")
            with mlflow.start_run(run_name=name) as run:
                mlflow.log_params(parameters(settings, engine))
                metrics = measure(engine, "dev")
                log_numbers("dev", metrics)
            trials.append((metrics, name, settings, engine, run.info.run_id))

    # max garde le premier en cas d'égalité : le seuil le plus bas
    dev, name, settings, engine, run_id = max(trials, key=lambda trial: trial[0]["answer_f1"])
    print(f"\n=== Meilleur sur dev : {name} (F1 {dev['answer_f1']:.3f}). Validation sur test2 :")
    engine.min_score = settings.rag_min_score
    test2 = measure(engine, "test2")
    reasons = rejection_reasons("dev", dev) + rejection_reasons("test2", test2)
    with mlflow.start_run(run_id=run_id):
        log_numbers("test2", test2)
        mlflow.set_tag("validation", "refusé" if reasons else "retenu")
    if reasons:
        # Dans GitHub Actions, « ::error:: » affiche le motif sur la page de l'exécution
        prefix = "::error::" if os.getenv("GITHUB_ACTIONS") else ""
        sys.exit(f"{prefix}Modèle refusé, rien ne sera déployé : {' ; '.join(reasons)}")

    engine.index.save(SELECTED_DIR)
    comment = f"{name} : F1 {dev['answer_f1']:.3f} sur dev, {test2['answer_f1']:.3f} sur test2 (run MLflow {run_id})"
    MODEL_FILE.write_text(model_file(settings, comment), encoding="utf-8")
    print(f"\nModèle retenu et enregistré dans {SELECTED_DIR.name}/ — {comment}")


if __name__ == "__main__":
    main()
