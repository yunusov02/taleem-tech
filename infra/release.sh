#!/usr/bin/env bash
# A new version on the server. Run as the user tizm: /srv/tizm/app/infra/release.sh
set -euo pipefail

cd "$(dirname "$0")/.."
www=/srv/tizm/www

git pull --ff-only
(cd backend && venv/bin/pip install --quiet --requirement requirements.txt)
(cd frontend && npm ci --no-fund --no-audit && npm run build)

(cd backend && venv/bin/alembic upgrade head)
sudo systemctl restart tizm-api tizm-worker

for _ in {1..20}; do
    curl --silent --fail --output /dev/null -H "Host: tizm.qtest.uz" \
        http://127.0.0.1:8010/api/v1/health && is_alive=1 && break
    sleep 1
done
[[ -n "${is_alive:-}" ]] || { echo "API javob bermayapti: journalctl -u tizm-api" >&2; exit 1; }

# New files first, then the page that asks for them. Files of older versions stay for a
# month: whoever has a page open can continue.
cp -r frontend/dist/assets "$www/"
find frontend/dist -maxdepth 1 -type f ! -name index.html -exec cp {} "$www/" \;
cp frontend/dist/index.html "$www/index.html.new"
mv "$www/index.html.new" "$www/index.html"
find "$www/assets" -type f -mtime +30 -delete
echo "Tayyor: $(git log -1 --format='%h %s')"

# This one runs as root from its own copy.
for file in domains.sh own-domain.conf; do
    copy=/usr/local/lib/tizm/$file
    [[ ! -e $copy ]] || cmp --silent "infra/$file" "$copy" ||
        echo "infra/$file o'zgargan: docs/deploy.md, 11-bo'limdagi install qatorlarini bajaring"
done
