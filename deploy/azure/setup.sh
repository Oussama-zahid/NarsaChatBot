#!/usr/bin/env bash
# Prépare Azure pour le NARSA Chatbot. À lancer dans Azure Cloud Shell (mode d'emploi : README.md).
#
# Crée, dans un seul groupe de ressources : l'application web et son plan (B1), la base Azure SQL
# (Basic) et l'identité avec laquelle GitHub Actions déploie, sans mot de passe à recopier.
# Aucun mot de passe n'est affiché : ils sont enregistrés dans les réglages de l'application web.
# Relancer le script est sans danger : ce qui existe est gardé, seuls les mots de passe de la base
# sont renouvelés.

set -Eeuo pipefail

GROUP="rg-narsa-chatbot"
PLAN="plan-narsa-chatbot"
IDENTITY="id-narsa-github"
WANTED_APP_NAME="${APP_NAME:-narsa-chatbot-projet}"
DB_NAME="NarsaChatbot"
DB_ADMIN="narsa_admin"
DB_USER="narsa_app"
# Seule la branche main de ce dépôt peut utiliser l'identité. Les numéros sont ceux du compte et du
# dépôt GitHub : un autre dépôt créé plus tard sous le même nom n'aurait aucun droit.
GITHUB_SUBJECT="repo:Oussama-zahid@191495844/NarsaChatBot@1497017820:ref:refs/heads/main"
# Des plus proches du Maroc aux plus lointaines ; un abonnement étudiant n'en autorise que quelques-unes
PREFERRED_REGIONS="spaincentral francecentral italynorth switzerlandnorth germanywestcentral
  westeurope northeurope uksouth austriaeast denmarkeast polandcentral swedencentral norwayeast uaenorth"
# Client SQL officiel de Microsoft, absent de Cloud Shell
SQLCMD_URL="https://github.com/microsoft/go-sqlcmd/releases/download/v1.11.0/sqlcmd-linux-amd64.tar.bz2"
SQLCMD_SHA256="2e41111d2e00782d50b9f8887bf603890af1e85e308708703e4ce27dc3c410e7"

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
trap 'printf "\nERREUR à la ligne %s : lire le message ci-dessus, puis relancer le script.\n" "$LINENO ${BASH_LINENO[*]}" >&2' ERR

step() { printf '\n==> %s\n' "$*"; }
fail() { printf '\nERREUR : %s\n' "$*" >&2; exit 1; }
quiet() { "$@" --only-show-errors --output none; }
exists() { "$@" --only-show-errors --output none 2>/dev/null; }
password() { echo "Az-$(openssl rand -hex 16)-A1"; }

# Lance une commande de création dans chaque région, jusqu'à la première qui l'accepte (→ $region)
create_in_first_region() {
  for region in "${regions[@]}"; do
    echo "    essai dans $region…"
    if quiet "$@" --location "$region" 2>"$work/erreur"; then
      echo "    accepté."
      return
    fi
    echo "    refusé : $(tr '\n' ' ' <"$work/erreur" | cut -c1-240)"
  done
  fail "aucune région n'accepte cette ressource (motifs ci-dessus)."
}

step "Outils nécessaires"
for tool in az curl openssl python3 sha256sum; do
  command -v "$tool" >/dev/null || fail "« $tool » est absent : lancer ce script dans Azure Cloud Shell, en Bash."
done
curl -fsSL --retry 3 -o "$work/sqlcmd.tar.bz2" "$SQLCMD_URL"
sha256sum --check --quiet <<<"$SQLCMD_SHA256  $work/sqlcmd.tar.bz2"
python3 -c 'import sys, tarfile; tarfile.open(sys.argv[1]).extract("sqlcmd", sys.argv[2], filter="data")' "$work/sqlcmd.tar.bz2" "$work"
"$work/sqlcmd" --version >/dev/null

step "Abonnement utilisé"
subscription=$(az account show --query id --output tsv 2>/dev/null || true)
[[ -n "$subscription" ]] || fail "aucun abonnement Azure sur ce compte."
tenant=$(az account show --query tenantId --output tsv)
echo "    $(az account show --query name --output tsv)"
suffix=$(printf %s "$subscription" | sha256sum | cut -c1-6)
SQL_SERVER="sql-narsa-$suffix"

step "Activation des services Azure nécessaires (peut prendre quelques minutes)"
for provider in Microsoft.Web Microsoft.Sql Microsoft.ManagedIdentity; do
  quiet az provider register --namespace "$provider" --wait
done

step "Régions autorisées par l'abonnement"
allowed=$(az policy assignment list --disable-scope-strict-match true \
  --query "[].parameters.listOfAllowedLocations.value[]" --output tsv 2>/dev/null || true)
regions=()
for region in $PREFERRED_REGIONS; do
  if [[ -z "$allowed" ]] || grep -qx "$region" <<<"$allowed"; then regions+=("$region"); fi
done
for region in $allowed; do
  [[ " ${regions[*]} " == *" $region "* ]] || regions+=("$region")
done
[[ ${#regions[@]} -gt 0 ]] || fail "aucune région autorisée trouvée."
echo "    ${regions[*]}"

step "Groupe de ressources $GROUP"
if [[ "$(az group exists --name "$GROUP")" != true ]]; then
  quiet az group create --name "$GROUP" --location "${regions[0]}"
fi

step "Plan App Service B1"
if ! exists az appservice plan show --resource-group "$GROUP" --name "$PLAN"; then
  create_in_first_region az appservice plan create --resource-group "$GROUP" --name "$PLAN" --is-linux --sku B1
  # La base sera créée de préférence dans la même région que l'application
  chosen="$region"
  others=()
  for region in "${regions[@]}"; do [[ "$region" == "$chosen" ]] || others+=("$region"); done
  regions=("$chosen" "${others[@]}")
fi

step "Application web"
app=$(az webapp list --resource-group "$GROUP" --query "[0].name" --output tsv)
if [[ -z "$app" ]]; then
  # Le nom fait partie de l'adresse du site : il doit être unique dans tout Azure
  for app in "$WANTED_APP_NAME" "$WANTED_APP_NAME-$suffix"; do
    if quiet az webapp create --resource-group "$GROUP" --plan "$PLAN" --name "$app" \
      --sitecontainers-app true --https-only true --min-tls-version 1.2 2>"$work/erreur"; then break; fi
    echo "    « $app » refusé : $(tr '\n' ' ' <"$work/erreur" | cut -c1-240)"
    app=""
  done
  [[ -n "$app" ]] || fail "l'application web n'a pas pu être créée (motifs ci-dessus)."
fi
# Toujours active : sinon l'application s'arrête après 20 minutes sans visite
quiet az webapp config set --resource-group "$GROUP" --name "$app" --always-on true --ftps-state Disabled
quiet az webapp log config --resource-group "$GROUP" --name "$app" --docker-container-logging filesystem
host=$(az webapp show --resource-group "$GROUP" --name "$app" --query defaultHostName --output tsv)
echo "    https://$host"

step "Base de données Azure SQL (Basic)"
admin_password=$(password)
user_password=$(password)
if exists az sql server show --resource-group "$GROUP" --name "$SQL_SERVER"; then
  quiet az sql server update --resource-group "$GROUP" --name "$SQL_SERVER" --admin-password "$admin_password"
else
  create_in_first_region az sql server create --resource-group "$GROUP" --name "$SQL_SERVER" \
    --admin-user "$DB_ADMIN" --admin-password "$admin_password" --minimal-tls-version 1.2
fi
# 0.0.0.0 : règle spéciale d'Azure, « services Azure seulement ». La base reste fermée à Internet.
quiet az sql server firewall-rule create --resource-group "$GROUP" --server "$SQL_SERVER" \
  --name services-azure --start-ip-address 0.0.0.0 --end-ip-address 0.0.0.0
# Tout passe par le port 1433, comme avec un SQL Server ordinaire
quiet az sql server conn-policy update --resource-group "$GROUP" --server "$SQL_SERVER" --connection-type Proxy
if ! exists az sql db show --resource-group "$GROUP" --server "$SQL_SERVER" --name "$DB_NAME"; then
  quiet az sql db create --resource-group "$GROUP" --server "$SQL_SERVER" --name "$DB_NAME" \
    --service-objective Basic --backup-storage-redundancy Local
fi

step "Compte $DB_USER, limité à cette base"
# Le mot de passe passe par l'environnement : il n'apparaît ni à l'écran ni dans la liste des programmes
sql() { # compte, mot de passe, requête
  SQLCMDPASSWORD="$2" "$work/sqlcmd" -b -l 30 -N true -S "$SQL_SERVER.database.windows.net" -d "$DB_NAME" -U "$1" -Q "$3"
}
# Une règle de pare-feu ou un mot de passe tout neuf met parfois quelques minutes à s'appliquer
wait_for_login() { # compte, mot de passe
  for _ in $(seq 18); do
    if sql "$1" "$2" "SELECT 1" >"$work/erreur" 2>&1; then return; fi
    echo "    pas encore ($1) : $(tr '\n' ' ' <"$work/erreur" | cut -c1-160)"
    sleep 10
  done
  fail "connexion à la base impossible : $(cat "$work/erreur")"
}
wait_for_login "$DB_ADMIN" "$admin_password"
USER_PASSWORD="$user_password" sql "$DB_ADMIN" "$admin_password" "
  IF USER_ID(N'$DB_USER') IS NULL CREATE USER [$DB_USER] WITH PASSWORD = N'\$(USER_PASSWORD)';
  ELSE ALTER USER [$DB_USER] WITH PASSWORD = N'\$(USER_PASSWORD)';
  ALTER ROLE db_owner ADD MEMBER [$DB_USER];"
wait_for_login "$DB_USER" "$user_password"
echo "    connexion réussie avec le compte de l'application."

step "Réglages de l'application web"
# Un secret déjà enregistré est gardé : le changer déconnecterait les utilisateurs
secret() { # nom, longueur en octets
  local value
  value=$(az webapp config appsettings list --resource-group "$GROUP" --name "$app" \
    --query "[?name=='$1'].value" --output tsv)
  echo "${value:-$(openssl rand -hex "$2")}"
}
jwt_secret=$(secret JWT_SECRET 32)
admin_code=$(secret ADMIN_SIGNUP_CODE 8)
test_password=$(secret SMOKE_TEST_PASSWORD 16)
# Les conteneurs d'une même application se joignent par 127.0.0.1. Pas d'OLLAMA_URL : sans carte
# graphique, le chatbot répond en mode extractif.
cat >"$work/reglages.json" <<JSON
{
  "APP_ENV": "production",
  "BACKEND_URL": "http://127.0.0.1:8000",
  "AI_ENGINE_URL": "http://127.0.0.1:8001",
  "CORS_ORIGINS": "https://$host",
  "DB_HOST": "$SQL_SERVER.database.windows.net",
  "DB_PORT": "1433",
  "DB_NAME": "$DB_NAME",
  "DB_USER": "$DB_USER",
  "DB_PASSWORD": "$user_password",
  "JWT_SECRET": "$jwt_secret",
  "ADMIN_SIGNUP_CODE": "$admin_code",
  "SMOKE_TEST_PASSWORD": "$test_password",
  "WEBSITES_CONTAINER_START_TIME_LIMIT": "600"
}
JSON
quiet az webapp config appsettings set --resource-group "$GROUP" --name "$app" --settings "@$work/reglages.json"

step "Identité de GitHub Actions"
identity_region=$(az webapp show --resource-group "$GROUP" --name "$app" --query location --output tsv | tr -d ' ' | tr '[:upper:]' '[:lower:]')
if ! exists az identity show --resource-group "$GROUP" --name "$IDENTITY"; then
  quiet az identity create --resource-group "$GROUP" --name "$IDENTITY" --location "$identity_region"
fi
quiet az identity federated-credential create --resource-group "$GROUP" --identity-name "$IDENTITY" \
  --name github-main --issuer https://token.actions.githubusercontent.com \
  --subject "$GITHUB_SUBJECT" --audiences api://AzureADTokenExchange
principal=$(az identity show --resource-group "$GROUP" --name "$IDENTITY" --query principalId --output tsv)
client=$(az identity show --resource-group "$GROUP" --name "$IDENTITY" --query clientId --output tsv)
app_id=$(az webapp show --resource-group "$GROUP" --name "$app" --query id --output tsv)
# Droit limité à cette application web : ni la base ni le reste de l'abonnement
for attempt in 1 2 3 4 5 6; do
  if quiet az role assignment create --assignee-object-id "$principal" --assignee-principal-type ServicePrincipal \
    --role "Website Contributor" --scope "$app_id" 2>"$work/erreur"; then break; fi
  [[ "$attempt" != 6 ]] || fail "droit de déploiement refusé : $(cat "$work/erreur")"
  sleep 10
done

cat <<FIN

================================================================================
Azure est prêt. Sur GitHub : Settings > Secrets and variables > Actions

  Onglet « Secrets » (New repository secret)
    AZURE_CLIENT_ID         $client
    AZURE_TENANT_ID         $tenant
    AZURE_SUBSCRIPTION_ID   $subscription

  Onglet « Variables » (New repository variable)
    AZURE_WEBAPP_NAME       $app

Adresse du site, après le premier déploiement : https://$host
================================================================================
FIN
