FROM metacubex/mihomo:v1.19.35 AS core
FROM caddy:2.11.9-alpine AS edge
FROM alpine:3.20
RUN apk add --no-cache python3 curl
COPY --from=core /mihomo /usr/local/bin/core
COPY --from=edge /usr/bin/caddy /usr/local/bin/edge
COPY --from=edge /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt
COPY app/ /etc/app/
EXPOSE 10000
CMD ["/bin/sh", "/etc/app/start.sh"]
