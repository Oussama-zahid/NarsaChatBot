"""Transforme les résultats de JMeter en décision : le pipeline continue, ou s'arrête (code 1).

JMeter ne signale pas un seuil dépassé par un échec : ce script relit results.jtl et compare
les questions posées au chatbot (pas la préparation du compte) aux deux seuils du TP.

    python load-tests/check_results.py results.jtl
"""

import csv
import math
import os
import sys

LABEL = "Question au chatbot"  # nom de la requête dans chatbot.jmx
MAX_ERROR_RATE = 0.01
MAX_P95_MS = 500


def main(path: str) -> None:
    with open(path, encoding="utf-8", newline="") as file:
        rows = [row for row in csv.DictReader(file) if row["label"] == LABEL]
    if not rows:
        sys.exit(f"Aucune requête « {LABEL} » dans {path} : le test n'a pas eu lieu")

    errors = sum(row["success"].lower() != "true" for row in rows)
    times = sorted(int(row["elapsed"]) for row in rows)
    error_rate = errors / len(rows)
    p95 = times[math.ceil(0.95 * len(times)) - 1]

    print(f"Questions posées : {len(rows)}")
    print(f"Taux d'erreur    : {error_rate:.1%} (maximum {MAX_ERROR_RATE:.0%})")
    print(f"Temps médian     : {times[(len(times) - 1) // 2]} ms")
    print(f"Temps P95        : {p95} ms (maximum {MAX_P95_MS} ms)")
    if error_rate > MAX_ERROR_RATE or p95 > MAX_P95_MS:
        # Dans GitHub Actions, « ::error:: » affiche le motif sur la page de l'exécution
        prefix = "::error::" if os.getenv("GITHUB_ACTIONS") else ""
        measures = f"{error_rate:.1%} d'erreurs, P95 de {p95} ms"
        sys.exit(f"{prefix}Performances insuffisantes ({measures}) : pas de déploiement")
    print("Performances validées")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "results.jtl")
