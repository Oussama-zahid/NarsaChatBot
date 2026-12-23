# Test de charge (k6)

[`chatbot.js`](chatbot.js) simule des utilisateurs sur la pile complète, à travers Nginx, pendant une
minute. Deux scénarios en même temps :

- **navigation** : jusqu'à 30 utilisateurs qui rouvrent l'application (session et conversations) ;
- **questions** : `CHAT_USERS` utilisateurs (2 par défaut) qui posent une question, lisent la réponse
  2 secondes, puis recommencent.

```bash
docker compose up --build -d                                   # la pile doit tourner
docker compose --profile load run --rm k6                      # 2 personnes posent des questions
docker compose --profile load run --rm -e CHAT_USERS=5 k6      # 5 personnes
```

Rien à installer : k6 tourne dans Docker. Le test crée un seul compte, `charge-k6@example.com`, et
supprime ses conversations à la fin, pour ne pas fausser les statistiques de l'administrateur.

## Seuils

Le test échoue si l'un d'eux est dépassé ; la CI le lance à chaque push, avec 5 personnes qui posent
des questions, sans modèle local.

| Seuil | Pourquoi |
|---|---|
| plus de 99 % des vérifications réussies | chaque réponse est lue, pas seulement son code HTTP |
| moins de 1 % de requêtes en échec | |
| navigation : 95 % des requêtes sous 1 s | l'ouverture de l'application reste fluide |
| question : 95 % des réponses sous 30 s | au-delà, le Frontend abandonne |

## Résultats du 22 décembre 2026

Mesurés sur la machine de développement (20 threads, 16 Go de mémoire, NVIDIA RTX A2000 8 Go), où
une seconde pile Docker et d'autres logiciels tournaient aussi.

| | Sans modèle local, 5 personnes | Modèle local, 2 personnes |
|---|---|---|
| Requêtes en une minute | 2 757 | 2 774 |
| Requêtes en échec | 0 % | 0 % |
| Navigation, 95 % sous | 449 ms | 134 ms |
| Réponse à une question, médiane | 70 ms | 11,5 s |
| Réponse à une question, 95 % sous | 289 ms | 15,5 s |

Lecture :

- **Le modèle local est la limite, pas l'application.** Le GPU rédige une réponse à la fois, en 5 s
  environ : une dizaine de réponses par minute. Les autres questions attendent leur tour ; après 20 s,
  l'AI Engine renvoie la réponse extractive, sans modèle. Pour servir plus de monde : un GPU plus
  puissant, ou un modèle distant.
- **La mémoire est l'autre limite.** Le même test, refait quand il restait moins de 2 Go libres, a
  échoué : navigation à 8 s et connexions à SQL Server refusées, dès une personne. Avec 5 personnes,
  7 questions sur 16 sont restées sans réponse. Sur une machine de 16 Go, fermer les logiciels
  inutiles et limiter le cache d'Ollama
  (voir [ai-engine/README.md](../ai-engine/README.md#mémoire-utilisée-par-ollama)).
- **Ce que le test a fait corriger** : le Backend ouvrait 708 connexions à SQL Server par minute de
  test ; il en garde désormais 20 ouvertes et n'en ouvre plus que 81 (`backend/app/db/engine.py`).
