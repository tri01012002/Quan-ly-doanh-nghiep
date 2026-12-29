# Chạy trong postgres của máy cũ (dong-goi.ps1): đếm dòng từng bảng và pg_dump trên cùng một ảnh chụp dữ liệu.
set -euo pipefail
cd /tmp; umask 077
coproc DB { psql -U spa -d spa -qtA -v ON_ERROR_STOP=1; }
echo "begin isolation level repeatable read read only; select pg_export_snapshot();" >&"${DB[1]}"
read -r anh <&"${DB[0]}"
pg_dump -U spa -d spa -Fc --no-owner --snapshot="$anh" -f spa.dump
echo "select format('select %L || '' '' || count(*) from %I;', tablename, tablename) from pg_tables where schemaname='public' order by tablename \\gexec" >&"${DB[1]}"
echo "\\echo HET" >&"${DB[1]}"
: > dem.txt
while read -r dong <&"${DB[0]}"; do [ "$dong" = HET ] && break; echo "$dong" >> dem.txt; done
echo "commit; \\q" >&"${DB[1]}"
[ -s dem.txt ] && [ -s spa.dump ]
