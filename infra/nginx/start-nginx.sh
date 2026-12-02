#!/bin/sh
set -eu
umask 077
awk -f /opt/riskdesk/render-upstreams.awk /etc/resolv.conf > /tmp/nginx-upstreams.conf
exec nginx -g 'daemon off;'
