"""Questions à revoir, tirées des journaux : le travail du « bot trainer ».

Le chatbot écrit une ligne JSON par question (AI Engine, `"event": "query"`) et par avis
(Backend, `"event": "feedback"`). Ce script les relit et liste les questions à examiner :
- celles qui n'ont rien trouvé (`not_found`, `off_topic`) : vraie question hors base, ou trou
  dans la base, ou formulation que le chatbot ne comprend pas ;
- celles dont la réponse a reçu 👎 ou un signalement, avec le commentaire de l'utilisateur.

Chaque candidate sort au format des jeux d'évaluation, avec `"expected": null` : la personne qui
relit choisit la ou les fiches attendues (ou `[]` si la question est vraiment hors base), puis
l'ajoute au jeu dev. Une question corrigée reste ainsi mesurée à chaque version.

    docker compose logs --no-log-prefix ai-engine backend > journaux.txt
    python -m evaluation.candidates journaux.txt > a_revoir.jsonl

Les journaux contiennent les questions des utilisateurs (200 caractères au plus) : ni eux ni la
liste produite ne doivent être versionnés.
"""

import argparse
import json
import sys
from collections.abc import Iterable
from pathlib import Path

from nlp.text import fold

UNANSWERED = frozenset({"not_found", "off_topic"})


def decode_line(raw: bytes) -> str:
    """Ligne de journal en texte : UTF-8 (Docker), sinon cp1252 (console Windows redirigée)."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def read_events(lines: Iterable[str]) -> list[dict]:
    """Les objets JSON des journaux ; les autres lignes (préfixe, texte libre) sont ignorées."""
    events = []
    for line in lines:
        start = line.find("{")
        if start < 0:
            continue
        try:
            event = json.loads(line[start:])
        except ValueError:
            continue
        if isinstance(event, dict) and "event" in event:
            events.append(event)
    return events


def find_candidates(events: Iterable[dict]) -> list[dict]:
    """Questions sans réponse ou mal notées, une seule fois chacune, dans l'ordre d'apparition."""
    events = list(events)
    queries = {event.get("request_id"): event for event in events if event["event"] == "query"}
    candidates: dict[str, dict] = {}

    def add(query: dict, reason: str, comment: str | None = None) -> None:
        key = fold(query.get("question", "")).strip()
        if not key:
            return
        candidate = candidates.setdefault(
            key,
            {
                "question": query["question"],
                "expected": None,
                "reasons": [],
                "outcome": query.get("outcome"),
                "cited": query.get("cited", []),
            },
        )
        if reason not in candidate["reasons"]:
            candidate["reasons"].append(reason)
        if comment:
            candidate.setdefault("comments", []).append(comment)

    for event in events:
        if event["event"] == "query" and event.get("outcome") in UNANSWERED:
            add(event, "rien trouvé")
        elif event["event"] == "feedback" and (event.get("rating") == "down" or event.get("reported")):
            query = queries.get(event.get("answer_request_id"))
            if query:
                add(query, "signalée" if event.get("reported") else "avis négatif", event.get("comment"))
    return list(candidates.values())


def main() -> None:
    parser = argparse.ArgumentParser(description="Liste les questions à revoir, tirées des journaux JSON.")
    parser.add_argument("journaux", nargs="*", type=Path, help="fichiers de journaux (par défaut : entrée standard)")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sources = [path.read_bytes() for path in args.journaux] or [sys.stdin.buffer.read()]
    lines = [decode_line(raw) for content in sources for raw in content.splitlines()]
    candidates = find_candidates(read_events(lines))
    for candidate in candidates:
        print(json.dumps(candidate, ensure_ascii=False))
    print(f"{len(candidates)} question(s) à revoir", file=sys.stderr)


if __name__ == "__main__":
    main()
