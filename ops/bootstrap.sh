#!/bin/bash
set -euo pipefail
umask 077
cd "$HOME/apps/onlynaiwas"
D=$PWD
C="$HOME/.config/onlynaiwas"
mkdir -p "$C" bin pkgs run logs data/{mysql,tmp} "$HOME/.config/systemd/user"
chmod 700 "$C" .
(( $(df -B1 --output=avail .|tail -1) > 10000000000 && $(du -s -B1 .|cut -f1) < 62000000000 ))
if [[ ! -x bin/usr/sbin/mysqld ]]; then
 (cd pkgs && apt-get download mysql-server-core-8.0 mysql-client-core-8.0 nginx-core libaio1 && for f in *.deb; do dpkg-deb -x "$f" ../bin; done)
fi
if [[ ! -x runtime/bin/pip ]]; then
 python3 -m venv --without-pip runtime
 curl -fsS https://bootstrap.pypa.io/get-pip.py -o pkgs/pip.py
 runtime/bin/python pkgs/pip.py --no-cache-dir
fi
runtime/bin/pip install -q --disable-pip-version-check --no-cache-dir -r requirements.txt
export LD_LIBRARY_PATH="$D/bin/usr/lib/x86_64-linux-gnu"
cat >run/mysql.cnf <<EOF
[mysqld]
basedir=$D/bin/usr
datadir=$D/data/mysql
socket=$D/run/mysql.sock
pid-file=$D/run/mysql.pid
lc-messages-dir=$D/bin/usr/share/mysql
secure-file-priv=NULL
tmpdir=$D/data/tmp
skip-networking
skip-log-bin
mysqlx=OFF
performance-schema=OFF
innodb-buffer-pool-size=96M
innodb-redo-log-capacity=48M
max-connections=30
character-set-server=utf8mb4
EOF
if [[ ! -d data/mysql/mysql ]]; then
 test ! -f "$C/mysql"
 runtime/bin/python - <<'PY'
import secrets,pathlib
c=pathlib.Path.home()/'.config/onlynaiwas'
for f in ['mysql','dbpass']:
 (c/f).write_text(secrets.token_hex(32))
(c/'admin.cnf').write_text('[client]\nuser=root\npassword='+(c/'mysql').read_text()+'\n')
PY
 bin/usr/sbin/mysqld --defaults-file="$D/run/mysql.cnf" --initialize-insecure
 touch run/initialize
fi
unit(){
 cat >"$HOME/.config/systemd/user/onlynaiwas-$1.service" <<EOF
[Unit]
Description=OnlyNaiwas $1
After=network.target $4
[Service]
WorkingDirectory=$D
Environment=LD_LIBRARY_PATH=$LD_LIBRARY_PATH
Environment=JEEKMIND_API_KEY_FILE=$C/jeekmind_api_key
Environment=PYTHONDONTWRITEBYTECODE=1
Environment=TMPDIR=$D/data/tmp
EnvironmentFile=-$C/settings
ExecStart=$2
UMask=0077
Nice=15
Restart=always
RestartSec=6
NoNewPrivileges=yes
LimitCORE=0
CPUQuota=$3%
MemoryMax=$5M
LogRateLimitIntervalSec=30s
LogRateLimitBurst=20
[Install]
WantedBy=default.target
EOF
}
unit db "$D/bin/usr/sbin/mysqld --defaults-file=$D/run/mysql.cnf" 60 "" 700
unit api "$D/runtime/bin/python -m uvicorn app.main:app --uds $D/run/api.sock --no-access-log --no-proxy-headers" 115 onlynaiwas-db.service 1650
unit web "$D/bin/usr/sbin/nginx -p $D/ -c $D/run/nginx.conf -g 'daemon off;'" 50 onlynaiwas-api.service 220
systemctl --user daemon-reload
systemctl --user enable --now onlynaiwas-db
for i in {1..25};do [[ -S run/mysql.sock ]] && break; sleep 1; done
if test -f run/initialize;then
 { printf "ALTER USER 'root'@'localhost' IDENTIFIED BY '%s';\n" "$(cat "$C/mysql")"
   printf "CREATE DATABASE IF NOT EXISTS naiwa; CREATE USER IF NOT EXISTS 'naiwa'@'localhost' IDENTIFIED BY '%s'; GRANT ALL ON naiwa.* TO 'naiwa'@'localhost';\n" "$(cat "$C/dbpass")"
 } | bin/usr/bin/mysql --no-defaults -uroot -S "$D/run/mysql.sock"
 rm run/initialize
fi
bin/usr/bin/mysql --defaults-file="$C/admin.cnf" -S "$D/run/mysql.sock" -e 'SELECT VERSION(); SHOW DATABASES;'
sed "s|@HOME@|$D|g; s|@UPSTREAM@|unix:$D/run/api.sock|g; s|@BIND@|100.124.27.124:8080|g" ops/nginx.conf >run/nginx.conf
bin/usr/sbin/nginx -p "$D/" -c "$D/run/nginx.conf" -t
