# Déploiement sur Azure

Le site en ligne est une application **App Service** (offre B1, Linux) composée de trois conteneurs, et
une base **Azure SQL** (offre Basic).

```
Navigateur ──https──> App Service : Nginx + React (8080) ──> Backend (8000) ──> AI Engine (8001)
                                                                 └──> Azure SQL (connexion chiffrée)
```

Les trois conteneurs partagent la même machine et se joignent par `127.0.0.1` ; seul Nginx reçoit les
visiteurs. Il n'y a pas de carte graphique sur App Service, donc pas de modèle local : le chatbot en
ligne répond en mode extractif, avec des extraits des fiches et leurs sources.

| Fichier | Rôle |
|---------|------|
| [setup.sh](setup.sh) | Crée tout sur Azure. À lancer une fois |
| [containers.json](containers.json) | Les trois conteneurs, complétés par la CI avec la version à déployer |
| [smoke_test.sh](smoke_test.sh) | Vérifie le site après chaque déploiement |

## Première installation (une fois)

Il faut un abonnement [Azure for Students](https://azure.microsoft.com/free/students) actif.

1. Ouvrir <https://shell.azure.com>, se connecter, choisir **Bash**. À la question sur le stockage,
   choisir **No storage account required**, puis l'abonnement **Azure for Students**.
2. Coller cette commande, puis Entrée, et laisser la fenêtre ouverte jusqu'au message « Azure est prêt » :

   ```bash
   curl -fsSL https://raw.githubusercontent.com/Oussama-zahid/NarsaChatBot/develop/deploy/azure/setup.sh -o setup.sh && bash setup.sh
   ```

3. Le script affiche trois identifiants et un nom. Les recopier sur GitHub, dans **Settings > Secrets
   and variables > Actions** :
   - onglet **Secrets** : `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID` ;
   - onglet **Variables** : `AZURE_WEBAPP_NAME`.

Le prochain push sur `main` déploie le site. Tant que `AZURE_WEBAPP_NAME` n'existe pas, le job de
déploiement est ignoré.

En cas d'erreur, lire le message et relancer le script : ce qui est déjà créé est gardé.

## À chaque push sur `main`

Le job « Déploiement · Azure App Service » de [ci.yml](../../.github/workflows/ci.yml) ne démarre que si
tout ce qui précède a réussi : tests, Quality Gate, F1 minimal du modèle, test JMeter. Il installe
**exactement les images qui viennent d'être testées**, puis vérifie que :

1. la nouvelle version répond (`GET /api/metrics` donne le commit en service) ;
2. l'AI Engine et la base sont joignables ;
3. le chatbot répond à une question en citant la bonne fiche.

GitHub se connecte à Azure sans mot de passe (OpenID Connect) : Azure n'accepte que la branche `main` de
ce dépôt, et seulement pour cette application web.

**Revenir à une version précédente** : onglet **Actions**, ouvrir l'exécution de cette version, puis
**Re-run jobs** sur le job de déploiement.

## Se servir du site

- **Créer un compte administrateur** : le code demandé est dans le portail Azure, application web >
  **Paramètres > Variables d'environnement** > `ADMIN_SIGNUP_CODE`.
- **Voir les journaux** : dans Cloud Shell,
  `az webapp log tail --resource-group rg-narsa-chatbot --name <nom de l'application>`.
- **Arrêter puis redémarrer** (essai de l'alerte « Site indisponible ») : boutons **Arrêter** et
  **Démarrer** de l'application web.

## Coût

L'application (B1) et la base (Basic) coûtent ensemble environ 20 $ par mois, pris sur le crédit étudiant
de 100 $. **Arrêter l'application ne suspend pas la facturation du plan.** Quand le site ne sert plus, tout
supprimer, base comprise, depuis Cloud Shell :

```bash
az group delete --name rg-narsa-chatbot
```
