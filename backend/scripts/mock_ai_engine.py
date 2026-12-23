"""Faux AI Engine pour les essais manuels du Backend, conforme à docs/API_CONTRACT.md (v1.3).

Ce n'est PAS l'AI Engine : aucune recherche ni génération, juste des réponses fixes
au bon format, pour tester l'intégration avant que le vrai service soit prêt.
Il ne renvoie volontairement pas de `trace` : aucune étape de recherche n'est exécutée,
le Frontend n'affiche donc aucune étape.

Lancement (depuis backend/) :
    python scripts/mock_ai_engine.py            # écoute sur http://localhost:8001

Mots-clés dans la question pour simuler les pannes :
    #lent       → répond après 30 s (dépasse AI_ENGINE_TIMEOUT)
    #erreur     → 500 INTERNAL_ERROR
    #pasprêt    → 503 NOT_READY
    #invalide   → 200 avec un corps qui n'est pas du JSON
"""

import asyncio
import time

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, PlainTextResponse

app = FastAPI(title="Mock AI Engine")


@app.get("/v1/health")
async def health():
    return {"status": "ok", "version": "0.0.0-mock", "index_loaded": True, "answer_mode": "extractive"}


@app.post("/v1/query")
async def query(request: Request):
    started = time.perf_counter()
    body = await request.json()
    if "question" not in body:
        return JSONResponse(
            status_code=400,
            content={"error": {"code": "INVALID_REQUEST", "message": "Le champ 'question' est obligatoire."}},
        )
    question = str(body["question"])
    if not question.strip():
        # Contrat v1.0 : champ présent mais invalide → 422
        return JSONResponse(
            status_code=422,
            content={"error": {"code": "VALIDATION_ERROR", "message": "Champ 'question' invalide : question vide."}},
        )

    if "#lent" in question:
        await asyncio.sleep(30)
    if "#erreur" in question:
        return JSONResponse(status_code=500, content={"error": {"code": "INTERNAL_ERROR", "message": "Erreur simulée"}})
    if "#pasprêt" in question:
        return JSONResponse(status_code=503, content={"error": {"code": "NOT_READY", "message": "Index non chargé"}})
    if "#invalide" in question:
        return PlainTextResponse("ceci n'est pas du JSON")

    history_size = len(body.get("history") or [])
    return {
        "answer": (
            f"**Réponse simulée** à : « {question} »\n\n"
            f"- session : `{body.get('session_id')}`\n- messages d'historique reçus : {history_size}"
        ),
        "sources": [
            {"document": "document_simule.pdf", "excerpt": "Extrait fictif utilisé pour la réponse.", "score": 0.9}
        ],
        "language": "fr",
        "confidence": 0.5,
        "processing_time_ms": round((time.perf_counter() - started) * 1000),
    }


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8001)
