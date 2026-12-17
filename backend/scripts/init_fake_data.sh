set -e

cd "$(dirname "$0")/.."

python3 -m fake_data.main
