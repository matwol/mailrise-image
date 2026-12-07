FROM alpine:3.25 AS base
# Package versions float within Alpine 3.25 for scheduled security rebuilds.

FROM base AS build
# hadolint ignore=DL3018
RUN apk upgrade --no-cache && apk add --no-cache python3 py3-pip patch
RUN python3 -m venv /opt/mailrise && /opt/mailrise/bin/pip install --no-cache-dir --upgrade pip setuptools

ADD https://github.com/YoRyan/mailrise/archive/60d485e2ae22ae09ddeac25565c48e3455a8c1a7.tar.gz /tmp/mailrise.tar.gz
COPY patches/auth-failure.patch /tmp/auth-failure.patch
COPY patches/apprise-v2.patch /tmp/apprise-v2.patch
COPY patches/wheel-config.patch /tmp/wheel-config.patch
RUN echo "3eb147879b9a0b5c6e15cf38072dac1240a3485cce81ccc9c18e362c46a9e5b2  /tmp/mailrise.tar.gz" > /tmp/mailrise.sha256 \
    && sha256sum -c /tmp/mailrise.sha256 \
    && mkdir /tmp/mailrise-src \
    && tar -xzf /tmp/mailrise.tar.gz -C /tmp/mailrise-src --strip-components=1 \
    && patch -d /tmp/mailrise-src -p1 < /tmp/auth-failure.patch \
    && patch -d /tmp/mailrise-src -p1 < /tmp/apprise-v2.patch \
    && patch -d /tmp/mailrise-src -p1 < /tmp/wheel-config.patch \
    && SETUPTOOLS_SCM_PRETEND_VERSION_FOR_MAILRISE=1.4.0.dev1 /opt/mailrise/bin/pip install --no-cache-dir /tmp/mailrise-src 'apprise>=2.4,<3' \
    && /opt/mailrise/bin/pip check \
    && /opt/mailrise/bin/pip uninstall -y pip setuptools

FROM base AS runtime
# hadolint ignore=DL3018
RUN apk upgrade --no-cache && apk add --no-cache python3 ca-certificates \
    && addgroup -S -g 10001 mailrise \
    && adduser -S -u 10001 -G mailrise mailrise
COPY --from=build /opt/mailrise /opt/mailrise
ENV PATH="/opt/mailrise/bin:${PATH}"
USER 10001:10001
EXPOSE 8025
ENTRYPOINT ["mailrise"]
CMD ["/etc/mailrise.conf"]
