# Only run through server.py in a disposable, networkless container.
set -eu
umask 077
test "$(id -u)" != 0
mkdir /tmp/private
cd /tmp/private
export PGHOST=/tmp/private PGDATABASE=postgres PGUSER=postgres PGDATA=/tmp/private/data
secret() { head -c 32 /dev/urandom | base64; }
export PGPASSWORD="$(secret)"
a=$(secret)
b=$(secret)
reader=$(secret)
printf '%s\n' "$PGPASSWORD" > password
initdb -U postgres --no-locale --encoding=UTF8 -A scram-sha-256 --pwfile=password > init.log
pg_ctl -o "-c listen_addresses='' -k /tmp/private -c shared_buffers=16MB" -l server.log -w start >/dev/null
trap 'pg_ctl -m fast -w stop >/dev/null' EXIT
sql() { psql -XqAt -v ON_ERROR_STOP=1 "$@"; }
asrole() {
    case "$1" in
        blue) pw=$a ;;
        green) pw=$b ;;
        viewer) pw=$reader ;;
        *) exit 2 ;;
    esac
    PGPASSWORD=$pw sql -U "$1" -c "$2"
}
deny() {
    case "$1" in
        blue) pw=$a ;;
        viewer) pw=$reader ;;
        *) exit 2 ;;
    esac
    if PGPASSWORD=$pw sql -U "$1" -v VERBOSITY=verbose -c "$3" > /dev/null 2>error; then
        echo "Unexpected success for $1 ($2)" >&2
        exit 1
    fi
    grep -q "ERROR:  $2:" error || { cat error >&2; exit 1; }
}
sql <<SQL
CREATE ROLE blue LOGIN PASSWORD '$a';
CREATE ROLE green LOGIN PASSWORD '$b';
CREATE ROLE viewer LOGIN PASSWORD '$reader';
SQL
sql <<'SQL'
CREATE TABLE accounts(tenant text, account int, PRIMARY KEY(tenant,account));
CREATE TABLE entries(tenant text, request int, account int NOT NULL, cents int NOT NULL CHECK(cents>0),
 PRIMARY KEY(tenant,request), FOREIGN KEY(tenant,account) REFERENCES accounts);
INSERT INTO accounts VALUES ('blue',1),('green',1),('green',2);
INSERT INTO entries SELECT t, i, 1, i*7 + CASE WHEN t='blue' THEN 1 ELSE 2 END
 FROM generate_series(1,500) i CROSS JOIN (VALUES ('blue'),('green')) AS tenants(t);
ALTER TABLE entries ENABLE ROW LEVEL SECURITY;
ALTER TABLE entries FORCE ROW LEVEL SECURITY;
CREATE POLICY own_rows ON entries TO blue,green USING (tenant=current_user) WITH CHECK (tenant=current_user);
CREATE POLICY view_blue ON entries FOR SELECT TO viewer USING (tenant='blue');
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT SELECT,INSERT,UPDATE,DELETE ON entries TO blue,green;
GRANT SELECT ON entries TO viewer;
SQL
policies() {
    test "$(asrole blue "SELECT count(*),min(tenant),max(tenant) FROM entries")" = '500|blue|blue'
    test "$(asrole green "SELECT count(*),min(tenant),max(tenant) FROM entries")" = '500|green|green'
    test "$(asrole viewer "SELECT count(*),min(tenant),max(tenant) FROM entries")" = '500|blue|blue'
    test -z "$(asrole blue "UPDATE entries SET cents=1 WHERE tenant='green' RETURNING request")"
    test -z "$(asrole blue "DELETE FROM entries WHERE tenant='green' RETURNING request")"
    deny blue 42501 "INSERT INTO entries VALUES('green',501,1,10)"
    deny blue 42501 "UPDATE entries SET tenant='green' WHERE request=1"
    deny blue 23503 "INSERT INTO entries VALUES('blue',501,2,10)"
    deny blue 23505 "INSERT INTO entries VALUES('blue',1,1,10)"
    deny blue 42501 "SET ROLE green"
    deny blue 42501 "ALTER TABLE entries DISABLE ROW LEVEL SECURITY"
    deny blue 42501 "CREATE TABLE public.extra(i int)"
    deny blue 42501 "SELECT * FROM accounts"
    deny viewer 42501 "UPDATE entries SET cents=1"
    deny viewer 42501 "DELETE FROM entries"
    deny viewer 42501 "INSERT INTO entries VALUES('blue',501,1,10)"
}
policies
# Cancel an in-flight statement after a successful write in the same transaction.
deny blue 57014 "BEGIN; INSERT INTO entries VALUES('blue',501,1,11); SET LOCAL statement_timeout='70ms'; SELECT pg_sleep(1); COMMIT"
test "$(asrole blue 'SELECT count(*) FROM entries')" = 500
# The session holds a row lock and a repeatable snapshot until its client receives more SQL.
mkfifo pipe
PGPASSWORD=$a sql -U blue -v VERBOSITY=verbose <pipe >seen 2>stale &
pid=$!
exec 3>pipe
printf "%s\n" "BEGIN ISOLATION LEVEL REPEATABLE READ;" "SELECT cents FROM entries WHERE request=1 FOR UPDATE;" '\! touch ready' >&3
n=0
while ! test -f ready; do n=$((n+1)); test "$n" -lt 100; sleep .03; done
deny blue 55P03 "SET lock_timeout='80ms'; UPDATE entries SET cents=1 WHERE request=1"
asrole blue "UPDATE entries SET cents=100 WHERE request=2"
printf "%s\n" "SELECT cents FROM entries WHERE request=2;" "UPDATE entries SET cents=200 WHERE request=2;" >&3
exec 3>&-
if wait "$pid"; then exit 1; fi
grep -q 'ERROR:  40001:' stale || { cat stale >&2; exit 1; }
test "$(cat seen)" = "$(printf '8\n15')"
test "$(asrole blue 'SELECT cents FROM entries WHERE request=2')" = 100
asrole blue "UPDATE entries SET cents=15 WHERE request=2"
pg_dump -Fc -f snapshot postgres
asrole blue "INSERT INTO entries VALUES('blue',501,1,1)"
start=$(cut -d' ' -f1 /proc/uptime)
echo START_RESTORE
createdb recovered
pg_restore --exit-on-error --single-transaction -d recovered snapshot
export PGDATABASE=recovered
policies
sql -c 'SELECT tenant,request,account,cents FROM entries ORDER BY tenant,request'
sql -c 'SELECT tenant,account FROM accounts ORDER BY tenant,account'
echo END_RESTORE
awk -v start="$start" '{print $1-start}' /proc/uptime
postgres --version
