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
    engine.answer("Quel est l'âge minimum pour le permis ?")  # mise en route, hors mesure
    return engine


def run(engine: RagEngine, name: str) -> list[dict]:
    records = []
    for item in load_questions(QUESTION_SETS[name]):
        started = time.perf_counter()
        result = engine.answer(item["question"], previous_questions=item.get("history", []))
        latency = time.perf_counter() - started
        mode = result.trace.answer_mode if result.trace else "extractive"
        text = first_read(result.answer, mode)
        records.append(
            {
                "set": name,
                "question": item["question"],
                "history": item.get("history", []),
                "expected": item["expected"],
                "facts": item.get("facts", []),
                "language": result.language,
                "answer": result.answer,
                "docs": list(dict.fromkeys(s.passage.document_id for s in result.sources)),
                "mode": mode,
                "latency_s": round(latency, 2),
                "words": len(result.answer.split()),
                "first_read_words": len(text.split()),
                "arabic_share": round(arabic_share(text), 2),
            }
        )
    return records


def summarize(name: str, rows: list[dict]) -> None:
    domain = [r for r in rows if r["expected"]]
    absent = [r for r in rows if not r["expected"]]
    answered = [r for r in domain if r["docs"]]
    with_facts = [r for r in domain if r["facts"]]
    arabic = [r for r in answered if r["language"] == "ar"]
    latencies = sorted(r["latency_s"] for r in rows)
    strict = sum(r["docs"][0] in r["expected"] for r in answered)
    only_expected = sum(set(r["docs"]) <= set(r["expected"]) for r in answered)
    facts = sum(facts_found(r["facts"], r["answer"]) for r in with_facts if r["docs"])
    refused = sum(not r["docs"] for r in absent)
    drafted = sum(r["mode"] == "generative" for r in answered)
    print(f"=== {name}")
    print(f"  1re fiche citée attendue {strict}/{len(domain)}")
    print(f"  seulement des fiches attendues {only_expected}/{len(domain)}")
    print(f"  refus corrects {refused}/{len(absent)}, refus à tort {len(domain) - len(answered)}/{len(domain)}")
    print(f"  faits attendus {facts}/{sum(len(r['facts']) for r in with_facts)}")
    print(f"  rédigées par le modèle {drafted}/{len(answered)} réponses données")
    if answered:
        first = statistics.median(r["first_read_words"] for r in answered)
        total = statistics.median(r["words"] for r in answered)
        print(f"  mots (médiane) : lus d'abord {first:.0f}, en tout {total:.0f}")
    if arabic:
        in_arabic = sum(r["arabic_share"] > 0.5 for r in arabic)
        print(f"  question en arabe, lue d'abord en arabe : {in_arabic}/{len(arabic)}")
    p95 = latencies[int(0.95 * (len(latencies) - 1))]
    print(f"  temps : médiane {statistics.median(latencies):.1f} s, P95 {p95:.1f} s, max {latencies[-1]:.1f} s")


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
        summarize(name, rows)


if __name__ == "__main__":
    main()
