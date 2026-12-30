#!/bin/sh
set -eu
umask 077
key=$(head -c 36 /dev/urandom | base64)
# This read-only role only sees the operational views, never the chat tables.
# Feed the password via stdin, not command-line arguments.
psql -X -U support -h /var/run/postgresql -d support -v ON_ERROR_STOP=1 -q <<SQL
SET log_statement = 'none';
DO \$\$
BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='monitor_reader') THEN
   CREATE ROLE monitor_reader LOGIN;
 END IF;
END \$\$;
ALTER ROLE monitor_reader PASSWORD '$key';
GRANT USAGE ON SCHEMA public TO monitor_reader;
GRANT SELECT ON support_decisions,triage_log TO monitor_reader;
SQL
printf "%s" "$key" > /observe/key
chown 10001:10001 /observe/key
