# Surveillance : Prometheus et Grafana

```
Site sur Azure (GET /api/metrics) ──toutes les 15 s──> Prometheus ──> Grafana
```

Prometheus et Grafana tournent sur votre PC, dans Docker. Prometheus lit la page de métriques du site,
garde l'historique et évalue les alertes ; Grafana les affiche.

## Démarrer

Depuis la racine du projet :

```bash
docker compose -f monitoring/docker-compose.yml up -d      # démarrer
docker compose -f monitoring/docker-compose.yml down       # arrêter (l'historique est gardé)
```

- **Grafana** : <http://localhost:3000>. Le tableau de bord s'ouvre directement, en lecture seule. Pour le
  modifier : bouton **Sign in**, `admin` / `admin`, puis choisir un nouveau mot de passe.
- **Prometheus** : <http://localhost:9090>. Page **Status > Target health** : la cible
  `narsa-chatbot-azure` doit être **UP**.

Si le site ne s'appelle pas `narsa-chatbot-projet`, corriger son adresse dans
[prometheus.yml](prometheus.yml), puis relancer la première commande avec `--force-recreate`.

La liste **Site surveillé**, en haut du tableau de bord, passe du site Azure au chatbot lancé sur ce PC
avec `docker compose up` (cible `narsa-chatbot-local`, « DOWN » quand il est arrêté).

## Tableau de bord « Production Monitoring »

| Graphique | Ce qu'il montre |
|-----------|-----------------|
| Disponibilité | Prometheus arrive-t-il à lire le site ? |
| Questions posées | Usage du chatbot depuis le démarrage du site |
| Taux d'erreur | Part des requêtes en erreur 5xx sur 5 minutes |
| Version | Commit déployé : il change après chaque déploiement |
| Alertes | Alertes en attente (« Pending ») ou déclenchées (« Firing ») ; vide quand tout va bien |
| Questions par seconde | Charge |
| Temps de réponse moyen, et P95 | Latence ; ligne pointillée à 500 ms, comme le test JMeter |
| Résultat des questions | Réponse trouvée, aucune fiche, hors sujet, politesse |
| Mémoire du Backend | Consommation du processus |

« Pas de question sur la période » est normal quand personne n'utilise le site.

## Alertes ([alerts.yml](alerts.yml))

| Alerte | Condition | Durée |
|--------|-----------|-------|
| `SiteIndisponible` | `up = 0` | 1 minute |
| `ReponsesLentes` | P95 au-dessus de 500 ms | 2 minutes |
| `ErreursServeur` | plus de 5 % d'erreurs 5xx | 2 minutes |

Pour en voir une se déclencher : arrêter l'application web dans le portail Azure. Moins de deux minutes
plus tard, l'alerte passe à **Firing** ; elle disparaît après le redémarrage. Les alertes s'affichent
dans Grafana et sur <http://localhost:9090/alerts> ; aucun e-mail n'est envoyé.
