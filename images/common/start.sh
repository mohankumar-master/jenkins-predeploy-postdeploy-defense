#!/bin/sh
# Entrypoint: start optional helpers from /srv/boot.d, then the service.
for f in /srv/boot.d/*.sh; do [ -f "$f" ] && sh "$f" & done
exec gunicorn --chdir /srv -w 1 --threads 16 --backlog 128 -b 0.0.0.0:8080 -b 0.0.0.0:9090 shop:app
