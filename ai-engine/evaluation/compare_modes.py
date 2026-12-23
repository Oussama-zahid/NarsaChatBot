"""Compare la réponse extractive et la réponse hybride du modèle local sur les jeux d'évaluation.

L'évaluation principale (`evaluate.py`) mesure le mode extractif, déterministe. Ce script mesure ce
que change la réponse rédigée par le modèle local servi par Ollama : fiches citées, refus, faits
attendus, longueur de ce que l'usager lit d'abord, langue de la réponse et temps de réponse.

Lancement (depuis ai-engine/ ; pour `local` : Ollama lancé et `ollama pull qwen3:8b`) :
    python -m evaluation.compare_modes extractive
    OLLAMA_URL=http://localhost:11434 python -m evaluation.compare_modes local [jeu ...]

Les réponses, question par question, sont enregistrées dans evaluation/results/ (non versionné).
Les réponses du modèle peuvent varier légèrement d'une exécution à l'autre (calcul sur GPU),
malgré une température basse et une graine fixe. Résultats commentés : evaluation/README.md.
"""

import argparse
import json
import re
import statistics
import sys
import time

from config import get_settings
from evaluation.evaluate import EVALUATION_DIR, QUESTION_SETS, facts_found, load_questions
from rag.engine import RagEngine, create_engine

RESULTS_DIR = EVALUATION_DIR / "results"
ANSWER_FILES = {
    "extractive": RESULTS_DIR / "answers-extractive.json",
    "local": RESULTS_DIR / "answers-local.json",
}

_ARABIC = re.compile(r"[؀-ۿ]")
_LATIN = re.compile(r"[A-Za-zÀ-ÿ]")
# Trait qui sépare la réponse rédigée des extraits exacts (rag/answer.py, compose_hybrid_answer)
_EXTRACTS = "\n\n---\n\n"


def first_read(answer: str, mode: str) -> str:
    """Ce que l'usager lit d'abord : en mode génératif, la réponse rédigée, sans mention ni extraits."""
    if mode != "generative":
        return answer
    paragraphs = answer.split(_EXTRACTS)[0].strip().split("\n\n")
    mention = [p for p in paragraphs if p.startswith("*") and p.endswith("*") and not p.startswith("**")]
    return "\n\n".join(p for p in paragraphs if p not in mention)


def arabic_share(text: str) -> float:
    """Part des lettres arabes parmi les lettres arabes et latines du texte."""
    arabic, latin = len(_ARABIC.findall(text)), len(_LATIN.findall(text))
    return arabic / (arabic + latin) if arabic + latin else 0.0


class RecordingGenerator:
    """Le modèle de l'AI Engine, en gardant les passages qu'il a reçus : RAGAS juge la réponse sur eux."""

    def __init__(self, generator):
        self._generator = generator
        self.passages = []

    def __getattr__(self, name):
        return getattr(self._generator, name)

    def generate(self, question, passages, *args):
        self.passages = list(passages)
        return self._generator.generate(question, passages, *args)


def build_engine(mode: str) -> RagEngine:
    settings = get_settings().model_copy(update={"llm_api_key": None})
    if mode == "extractive":
        settings = settings.model_copy(update={"ollama_url": None})
    elif settings.ollama_url is None:
        sys.exit("Mode local : renseigner OLLAMA_URL (par exemple http://localhost:11434)")
    engine = create_engine(settings)
    warm_up = getattr(engine.generator, "warm_up", None)
    if warm_up is not None:
        warm_up()  # chargement du modèle en mémoire, hors mesure
        engine.generator = RecordingGenerator(engine.generator)
    engine.answer("Quel est l'âge minimum pour le permis ?")  # mise en route, hors mesure
    return engine


def run(engine: RagEngine, name: str) -> list[dict]:
    records = []
    for item in load_questions(QUESTION_SETS[name]):
        if engine.generator is not None:
            engine.generator.passages = []  # une question refusée avant la rédaction n'en transmet aucun
        started = time.perf_counter()
        result = engine.answer(item["question"], previous_questions=item.get("history", []))
        latency = time.perf_counter() - started
        mode = result.trace.answer_mode if result.trace else "extractive"
        text = first_read(result.answer, mode)
        passages = engine.generator.passages if engine.generator is not None else result.sources
        records.append(
            {
                "set": name,
                "question": item["question"],
                "history": item.get("history", []),
                "expected": item["expected"],
                "facts": item.get("facts", []),
                "language": result.language,
                "answer": result.answer,
                "first_read": text,
                # Passages transmis au modèle, avec le titre de leur fiche comme dans ses consignes
                "contexts": [f"{p.passage.document_label} — {p.passage.section}\n{p.passage.text}" for p in passages],
                "context_docs": list(dict.fromkeys(p.passage.document_id for p in passages)),
                "docs": list(dict.fromkeys(s.passage.document_id for s in result.sources)),
                "mode": mode,
                "latency_s": round(latency, 2),
                "words": len(result.answer.split()),
                "first_read_words": len(text.split()),
                "arabic_share": round(arabic_share(text), 2),
            }
        )
    return records


def measure(rows: list[dict]) -> dict:
    """Mesures d'un jeu, en nombres (affichées ici, enregistrées dans MLflow par track.py)."""
    domain = [r for r in rows if r["expected"]]
    absent = [r for r in rows if not r["expected"]]
    answered = [r for r in domain if r["docs"]]
    with_facts = [r for r in domain if r["facts"]]
    arabic = [r for r in answered if r["language"] == "ar"]
    latencies = sorted(r["latency_s"] for r in rows)
    return {
        "domain": len(domain),
        "absent": len(absent),
        "answered": len(answered),
        "first_cited_expected": sum(r["docs"][0] in r["expected"] for r in answered),
        "only_expected_cited": sum(set(r["docs"]) <= set(r["expected"]) for r in answered),
        "correct_refusals": sum(not r["docs"] for r in absent),
        "false_refusals": len(domain) - len(answered),
        "facts": sum(len(r["facts"]) for r in with_facts),
        "facts_found": sum(facts_found(r["facts"], r["answer"]) for r in with_facts if r["docs"]),
        "drafted": sum(r["mode"] == "generative" for r in answered),
        "first_read_words_median": statistics.median(r["first_read_words"] for r in answered) if answered else 0,
        "words_median": statistics.median(r["words"] for r in answered) if answered else 0,
        "arabic": len(arabic),
        "arabic_first": sum(r["arabic_share"] > 0.5 for r in arabic),
        "latency_median_s": statistics.median(latencies),
        "latency_p95_s": latencies[int(0.95 * (len(latencies) - 1))],
        "latency_max_s": latencies[-1],
    }


def print_measures(name: str, m: dict) -> None:
    print(f"=== {name}")
    print(f"  1re fiche citée attendue {m['first_cited_expected']}/{m['domain']}")
    print(f"  seulement des fiches attendues {m['only_expected_cited']}/{m['domain']}")
    print(f"  refus corrects {m['correct_refusals']}/{m['absent']}, refus à tort {m['false_refusals']}/{m['domain']}")
    print(f"  faits attendus {m['facts_found']}/{m['facts']}")
    print(f"  rédigées par le modèle {m['drafted']}/{m['answered']} réponses données")
    print(f"  mots (médiane) : lus d'abord {m['first_read_words_median']:.0f}, en tout {m['words_median']:.0f}")
    if m["arabic"]:
        print(f"  question en arabe, lue d'abord en arabe : {m['arabic_first']}/{m['arabic']}")
    print(
        f"  temps : médiane {m['latency_median_s']:.1f} s, P95 {m['latency_p95_s']:.1f} s, "
        f"max {m['latency_max_s']:.1f} s"
    )


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("mode", choices=list(ANSWER_FILES))
    parser.add_argument("sets", nargs="*", default=list(QUESTION_SETS), help="jeux à mesurer (tous par défaut)")
    args = parser.parse_args()
    if unknown := set(args.sets) - set(QUESTION_SETS):
        parser.error(f"jeu inconnu : {', '.join(sorted(unknown))} (choix : {', '.join(QUESTION_SETS)})")

    engine = build_engine(args.mode)
    results = {name: run(engine, name) for name in args.sets}
    RESULTS_DIR.mkdir(exist_ok=True)
    ANSWER_FILES[args.mode].write_text(
        json.dumps([r for rows in results.values() for r in rows], ensure_ascii=False, indent=1), encoding="utf-8"
    )
    for name, rows in results.items():
        print_measures(name, measure(rows))


if __name__ == "__main__":
    main()
