#!/bin/bash
# Démarre SQL Server puis applique init.sql, à chaque démarrage : le script est sans effet sur une
# base qui existe déjà, et il reprend DB_PASSWORD si ce mot de passe a changé dans le .env.
set -euo pipefail

/opt/mssql/bin/sqlservr &
server=$!
# « docker compose stop » : laisse SQL Server écrire ses données avant de s'arrêter
trap 'kill -TERM "$server"' TERM INT

export SQLCMDPASSWORD="$MSSQL_SA_PASSWORD"
run_sql() { /opt/mssql-tools18/bin/sqlcmd -C -b -l 3 -S localhost -U sa "$@"; }

until run_sql -Q "SELECT 1" >/dev/null 2>&1; do
  kill -0 "$server" 2>/dev/null || { echo "SQL Server s'est arrêté : voir les messages ci-dessus" >&2; exit 1; }
  sleep 1
done
run_sql -i /database/init.sql
echo "Base NarsaChatbot prête"

# Le premier « wait » est interrompu par le signal d'arrêt ; le second attend la fin réelle
wait "$server" || true
wait "$server" || true
