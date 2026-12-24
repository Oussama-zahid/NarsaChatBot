"""Métriques du Backend au format Prometheus, publiées sur GET /api/metrics.

- `http_requests_total` et `http_request_duration_seconds` : nombre et durée des requêtes, par route
  (prometheus-fastapi-instrumentator) ;
- `narsa_questions_total` : questions qui ont reçu une réponse, selon ce que le chatbot en a fait ;
- `narsa_build_info` : version et commit en service, pour vérifier un déploiement ;
- `process_*` : mémoire et processeur (sous Linux, donc dans le conteneur).

La page ne contient que des totaux : ni question, ni compte, ni adresse e-mail.
"""

from typing import Any

from fastapi import FastAPI
from prometheus_client import CollectorRegistry, Counter, GCCollector, Info, PlatformCollector, ProcessCollector
from prometheus_fastapi_instrumentator import Instrumentator, metrics

# Bornes en secondes : resserrées autour de 0,5 s, le seuil du test de performance, puis jusqu'au
# délai du modèle local. Le P95 affiché par Grafana est estimé entre deux bornes.
DURATION_BUCKETS = (0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.75, 1, 2, 5, 10, 20, 30)

# Seules valeurs acceptées : une valeur inattendue de l'AI Engine ne crée pas de nouvelle série
_OUTCOMES = frozenset({"answered", "not_found", "off_topic", "small_talk"})
_ANSWER_MODES = frozenset({"extractive", "generative"})
_LANGUAGES = frozenset({"fr", "ar", "en"})
_UNKNOWN = "unknown"


class Metrics:
    def __init__(self, *, version: str, revision: str) -> None:
        # Un registre par application : celui de la bibliothèque, global, refuserait la deuxième
        # application créée dans le même processus (les tests en créent une par test)
        self.registry = CollectorRegistry()
        for collector in (ProcessCollector, PlatformCollector, GCCollector):
            collector(registry=self.registry)
        Info("narsa_build", "Version en service", registry=self.registry).info(
            {"version": version, "revision": revision}
        )
        self._questions = Counter(
            "narsa_questions_total",
            "Questions qui ont reçu une réponse du chatbot",
            ["outcome", "answer_mode", "language"],
            registry=self.registry,
        )

    def expose(self, app: FastAPI, path: str) -> None:
        """Mesure toutes les routes de l'application et publie les métriques sur `path`."""
        Instrumentator(excluded_handlers=[f"^{path}$"], registry=self.registry).add(
            metrics.default(latency_lowr_buckets=DURATION_BUCKETS, registry=self.registry)
        ).instrument(app).expose(app, endpoint=path, include_in_schema=True, tags=["metrics"])

    def count_question(self, trace: dict[str, Any] | None, language: str | None) -> None:
        trace = trace or {}
        self._questions.labels(
            outcome=_known(trace.get("outcome"), _OUTCOMES),
            answer_mode=_known(trace.get("answer_mode"), _ANSWER_MODES),
            language=_known(language, _LANGUAGES),
        ).inc()


def _known(value: object, accepted: frozenset[str]) -> str:
    return value if isinstance(value, str) and value in accepted else _UNKNOWN
