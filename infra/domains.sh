#!/usr/bin/env bash
# The own addresses of centres: gets their certificates and tells nginx about them.
# Runs as root every five minutes, see systemd/tizm-domains.timer. That is why it runs
# from a copy in /usr/local/lib/tizm: the user tizm must not be able to change it.
set -euo pipefail

app=${TIZM_APP:-/srv/tizm/app}
sites=${NGINX_SITES:-/etc/nginx/sites-enabled}
certificates=${CERTIFICATES:-/etc/letsencrypt/live}
template=$(dirname "$0")/own-domain.conf
new=$(mktemp)
trap 'rm -f "$new"' EXIT

# Nothing that comes from the database runs as root: only these lines are read from it.
tizm() { (cd "$app/backend" && sudo -u tizm venv/bin/python -m scripts.domains "$@"); }

# Our own files are right before and after it, so one wrong name cannot stop the others.
put() { # name, up to which line of the template
    local file=$sites/tizm-own-$1.conf old=
    sed -e "$2" -e "s/OWN_NAME/$1/g" "$template" >"$new"
    cmp --silent "$new" "$file" && return 0
    [[ -e $file ]] && old=$(<"$file")
    cat "$new" >"$file"
    if nginx -t 2>/dev/null; then
        systemctl reload nginx
        return 0
    fi
    if [[ -n $old ]]; then printf '%s\n' "$old" >"$file"; else rm "$file"; fi
    echo "nginx $1 uchun faylni qabul qilmadi" >&2
    return 1
}

# Through nginx, with the certificate, up to our program: only then do links lead there.
answers() {
    curl --silent --fail --max-time 10 --output /dev/null --resolve "$1:443:127.0.0.1" \
        "https://$1/api/v1/brand"
}

list=$(tizm list)
declare -A wanted=()

while read -r name status <&3; do
    # It goes into the settings of nginx, so it is looked at here once more.
    [[ $name =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$ ]] || continue
    wanted[$name]=1
    if [[ ! -e $certificates/$name/fullchain.pem ]]; then
        [[ $status != wait ]] || continue
        put "$name" '/^# --- with a certificate/,$d' || continue
        if ! certbot certonly --non-interactive --agree-tos --webroot -w /var/www/certbot \
            --deploy-hook "systemctl reload nginx" --cert-name "$name" -d "$name"; then
            tizm failed "$name"
            continue
        fi
    fi
    put "$name" '' || continue
    # If it does not answer yet, the next run will look again.
    [[ $status == live ]] || ! answers "$name" || tizm live "$name"
done 3<<<"$list"

# Names that a centre has given up, or that lead somewhere else now.
is_changed=
for file in "$sites"/tizm-own-*.conf; do
    [[ -e $file ]] || continue
    name=${file##*/tizm-own-}
    name=${name%.conf}
    [[ -n ${wanted[$name]:-} ]] && continue
    rm "$file"
    is_changed=1
    certbot delete --non-interactive --cert-name "$name" || true
done
[[ -z $is_changed ]] || systemctl reload nginx
