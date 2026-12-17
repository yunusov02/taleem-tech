#!/bin/sh
# A pretended operator, only for tests: two numbers for two centres, and two customers.
set -eu
OWN="$(hostname -i | cut -d' ' -f1)"
NAT=""
[ -n "${PHONE_ADDRESS:-}" ] && NAT="external_media_address=$PHONE_ADDRESS
external_signaling_address=$PHONE_ADDRESS
local_net=$OWN/16"
export NAT
mkdir -p /etc/asterisk
for file in /config/*; do envsubst '$NAT' < "$file" > "/etc/asterisk/$(basename "$file")"; done
exec asterisk -f -q
