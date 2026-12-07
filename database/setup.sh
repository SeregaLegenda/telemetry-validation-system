#!/bin/bash
set -e

SQLCMD=/opt/mssql-tools18/bin/sqlcmd

run_sql() {
    "$SQLCMD" -S sqlserver -U sa \
        -P "$MSSQL_SA_PASSWORD" -C -b "$@"
}

echo "Checking TelemetryDB..."

EXISTS=$(run_sql -h -1 -W -Q \
    "SET NOCOUNT ON; SELECT CASE WHEN DB_ID('TelemetryDB') IS NULL THEN 0 ELSE 1 END;" | tr -d '[:space:]')

if [ "$EXISTS" = "0" ]; then
    echo "Creating database..."
    run_sql -f 65001 -i /database/init.sql

    echo "Loading initial data..."
    run_sql -f 65001 -i /database/seed.sql

    echo "Database initialized successfully."
elif [ "$EXISTS" = "1" ]; then
    echo "Database already exists. Initialization skipped."
else
    echo "Database check failed."
    exit 1
fi