# The telephone exchange of Tizm: one for all centres. See docs/telephony.md.
FROM alpine:3.22

RUN apk add --no-cache asterisk asterisk-curl asterisk-srtp asterisk-opus openssl gettext-envsubst \
    && rm -rf /etc/asterisk \
    && mkdir -p /etc/asterisk /var/lib/asterisk/keys \
    && chown -R asterisk:asterisk /etc/asterisk /var/lib/asterisk /var/log/asterisk /var/spool/asterisk /var/run/asterisk

COPY etc /config
COPY start.sh /start.sh

USER asterisk
VOLUME /var/lib/asterisk
CMD ["sh", "/start.sh"]
