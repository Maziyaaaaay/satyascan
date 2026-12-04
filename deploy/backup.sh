#!/usr/bin/env bash
# Snapshot the SQLite database (online-safe via sqlite3's backup API) into
# ~/satyascan-backups, keeping the newest 14. Add to cron for daily backups:
#   0 3 * * * $HOME/satyascan/deploy/backup.sh >/dev/null 2>&1
set -euo pipefail
APP_DIR="${APP_DIR:-$HOME/satyascan}"
OUT_DIR="${OUT_DIR:-$HOME/satyascan-backups}"
mkdir -p "$OUT_DIR"
STAMP=$(date +%Y%m%d-%H%M%S)
python3 - "$APP_DIR/data/satyascan.db" "$OUT_DIR/satyascan-$STAMP.db" <<'EOF'
import sqlite3, sys
src = sqlite3.connect(sys.argv[1]); dst = sqlite3.connect(sys.argv[2])
src.backup(dst); dst.close(); src.close()
EOF
gzip "$OUT_DIR/satyascan-$STAMP.db"
ls -1t "$OUT_DIR"/satyascan-*.db.gz | tail -n +15 | xargs -r rm --
echo "Backup written: $OUT_DIR/satyascan-$STAMP.db.gz"
