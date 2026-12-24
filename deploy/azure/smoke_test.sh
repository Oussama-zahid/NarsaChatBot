#!/usr/bin/env bash
# Tests de fumée du site déployé :
#   SMOKE_TEST_PASSWORD=… ./smoke_test.sh https://site.azurewebsites.net [révision attendue]
#
# La révision (identifiant du commit) prouve que le test porte sur la nouvelle version : pendant un
# déploiement, Azure laisse l'ancienne répondre tant que la nouvelle n'a pas démarré.

set -euo pipefail

base="${1:?adresse du site}"
revision="${2:-}"
: "${SMOKE_TEST_PASSWORD:?mot de passe du compte de test}"
account='"email":"test-deploiement@example.com","password":"'"$SMOKE_TEST_PASSWORD"'"'

# Dans GitHub Actions, « ::error:: » affiche le message sur la page de l'exécution
fail() {
  echo "${GITHUB_ACTIONS:+::error::}ÉCHEC   $1" >&2
  exit 1
}

get() { curl -sS --max-time 15 "$base$1" "${@:2}"; }
post() { get "$1" -H 'Content-Type: application/json' -d "$2" "${@:3}"; }

# Interroge une page toutes les 10 secondes, 10 minutes au plus, jusqu'à y trouver le texte attendu
wait_for() { # description, page, texte
  local answer=""
  for _ in $(seq 60); do
    answer=$(get "$2" 2>&1 || true)
    if grep -qF -- "$3" <<<"$answer"; then
      echo "OK      $1"
      return
    fi
    sleep "${SMOKE_TEST_PAUSE:-10}"
  done
  fail "$1. Dernière réponse : ${answer:0:500}"
}

wait_for "la nouvelle version répond (GET /api/metrics)" /api/metrics "revision=\"$revision"
wait_for "AI Engine et base de données joignables (GET /api/chat/health)" /api/chat/health '"status":"ok"'
wait_for "le site s'affiche (GET /)" / '<div id="root">'

# Le compte de test est créé au premier déploiement, puis réutilisé. Textes sans accent : Git Bash,
# sous Windows, les enverrait mal codés.
session=$(post /api/auth/login "{$account}")
if ! grep -qF '"access_token"' <<<"$session"; then
  session=$(post /api/auth/register "{\"full_name\":\"Test automatique\",$account}")
fi
token=$(sed -nE 's/.*"access_token":"([^"]+)".*/\1/p' <<<"$session")
[[ -n "$token" ]] || fail "connexion du compte de test : ${session:0:300}"
echo "OK      connexion du compte de test"

answer=$(post /api/chat/message '{"message":"Quel est le prix de la visite technique ?"}' -H "Authorization: Bearer $token")
grep -qF 'Fiche C5' <<<"$answer" || fail "question au chatbot : ${answer:0:500}"
echo "OK      le chatbot répond en citant la bonne fiche"

# La conversation de test ne reste pas dans les statistiques de l'administrateur
conversation=$(sed -nE 's/.*"conversation_id":"([^"]+)".*/\1/p' <<<"$answer")
get "/api/conversations/$conversation" -X DELETE -H "Authorization: Bearer $token" --fail
echo "Tests de fumée réussis"
