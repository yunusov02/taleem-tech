set -e

cd "$(dirname "$0")/.."

python3 -m apps.db.init_db
