#!/bin/sh
# Puts the addresses and the password into the settings and starts.
set -eu
: "${TIZM_URL:?where the API is, e.g. http://api:8000}"
: "${PHONE_PASSWORD:?the same as in .env of Tizm}"
# The address by which telephones find this computer. Empty: only from itself.
export PHONE_ADDRESS="${PHONE_ADDRESS:-}"
export TIZM_URL PHONE_PASSWORD
OWN_ADDRESS="$(hostname -i | cut -d' ' -f1)"
export OWN_ADDRESS
if [ -n "$PHONE_ADDRESS" ] && [ "$PHONE_ADDRESS" != "$OWN_ADDRESS" ]; then
    export NAT="external_media_address=$PHONE_ADDRESS
external_signaling_address=$PHONE_ADDRESS
local_net=$OWN_ADDRESS/16"
    export ICE="$OWN_ADDRESS => $PHONE_ADDRESS,include_local_address"
else
    export NAT="" ICE=""
fi
for file in /config/*; do
    # Only ours: the dialplan has variables of its own.
    envsubst '$TIZM_URL $PHONE_PASSWORD $NAT $ICE' < "$file" > "/etc/asterisk/$(basename "$file")"
done
exec asterisk -f -q
