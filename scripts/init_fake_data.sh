set -e

cd "$(dirname "$0")/.."

python3 -m src.fake_data.main
