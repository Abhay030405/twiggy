#!/bin/sh
# Rehearse recovery: dump the application database, restore it into an empty database
# on the disposable test server, then compare and check integrity. Also proves the
# production roles. The application database is only ever read.
set -eu
started=$(date +%s)
dump=/tmp/twiggy.dump

app() { PGPASSWORD=$APP_PASSWORD psql -X -h db -U twiggy -d twiggy -Atq "$@"; }
admin() { PGPASSWORD=$TEST_PASSWORD psql -X -h test-db -U twiggy -v ON_ERROR_STOP=1 -Atq "$@"; }
counts="SELECT string_agg(t || '=' || n, ' ' ORDER BY t) FROM (
  SELECT table_name AS t, (xpath('/row/n/text()', query_to_xml(
    format('SELECT count(*) AS n FROM %I', table_name), false, true, '')))[1]::text AS n
  FROM information_schema.tables WHERE table_schema = 'public' AND table_type = 'BASE TABLE'
) x"

# Counts must describe the same moment as the dump, so retry if the app wrote meanwhile.
for attempt in 1 2 3 4 5; do
    before=$(app -c "$counts")
    PGPASSWORD=$APP_PASSWORD pg_dump -Fc -h db -U twiggy -d twiggy -f "$dump"
    [ "$before" = "$(app -c "$counts")" ] && break
    [ "$attempt" = 5 ] && { echo "The app never went idle"; exit 1; }
    sleep 2
done
sha256sum "$dump"

admin -d twiggy -c "DROP DATABASE IF EXISTS restore_drill" -c "CREATE DATABASE restore_drill"
PGPASSWORD=$TEST_PASSWORD pg_restore --exit-on-error -h test-db -U twiggy -d restore_drill "$dump"
after=$(admin -d restore_drill -c "$counts")
echo "source:   $before"
echo "restored: $after"
[ "$before" = "$after" ] || { echo "Counts differ after restore"; exit 1; }

broken=$(admin -d restore_drill -c "SELECT
  (SELECT count(*) FROM (SELECT confirmation_id FROM orders GROUP BY 1 HAVING count(*) > 1) d)
  + (SELECT count(*) FROM orders o WHERE NOT EXISTS (
      SELECT 1 FROM order_events e WHERE e.order_id = o.id AND e.status = 'PLACED'))
  + (SELECT count(*) FROM accounts a WHERE a.event_seq <> coalesce(
      (SELECT max(seq) FROM events e WHERE e.owner = a.key), a.event_seq))")
[ "$broken" = 0 ] || { echo "$broken integrity problems"; exit 1; }
echo "Order uniqueness, timelines and event continuity verified"

# Roles are server-wide, so clear leftovers from an earlier drill first.
admin -d twiggy -c "DROP DATABASE IF EXISTS roles_drill"
admin -d twiggy -c "DROP ROLE IF EXISTS twiggy_runtime" -c "DROP ROLE IF EXISTS twiggy_migrator"
admin -d twiggy -c "CREATE DATABASE roles_drill"
admin -d roles_drill -v migrator_password=drill-m -v runtime_password=drill-r -f /roles.sql
as() { PGPASSWORD=$2 psql -X -h test-db -U "$1" -d roles_drill -v ON_ERROR_STOP=1 -Atq -c "$3"; }
as twiggy_migrator drill-m "CREATE TABLE probe (id int PRIMARY KEY)"
as twiggy_runtime drill-r "INSERT INTO probe VALUES (1)"
for ddl in "CREATE TABLE nope (id int)" "DROP TABLE probe" "ALTER TABLE probe ADD x int" "CREATE ROLE nope"; do
    if as twiggy_runtime drill-r "$ddl" 2>/dev/null; then
        echo "Runtime role was allowed to: $ddl"
        exit 1
    fi
done
echo "Runtime role can write rows and cannot change the schema"
echo "Drill passed in $(($(date +%s) - started)) seconds"
