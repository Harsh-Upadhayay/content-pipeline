# Console broadcast capture: dnsmasq (fake Twitch DNS) and nginx-rtmp (the
# recorder). One image, two containers in the pod, each runs one of them.
# nginx.conf is generic and baked in; dnsmasq.conf holds LAN addresses, so it
# comes from deploy/config/ as a ConfigMap.
FROM alpine:3.24.4

RUN apk add --no-cache dnsmasq nginx nginx-mod-rtmp nginx-mod-stream \
 && test -f /usr/lib/nginx/modules/ngx_rtmp_module.so \
 && test -f /usr/lib/nginx/modules/ngx_stream_module.so
COPY nginx.conf /etc/nginx/rtmp.conf
# Fail the build on a config error rather than in the cluster.
RUN nginx -t -c /etc/nginx/rtmp.conf
# nginx's workers run as the "nginx" user and do the recording, so they need to
# own the folder they write into on the (root-owned) volume.
CMD ["sh", "-c", "mkdir -p /recordings/incoming && chown nginx:nginx /recordings/incoming && exec nginx -c /etc/nginx/rtmp.conf -g 'daemon off;'"]
