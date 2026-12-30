FROM alpine:3.25@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e AS base
# Dependabot updates this multi-platform digest weekly; APK packages stay current on scheduled rebuilds.

FROM base AS build
# hadolint ignore=DL3018
RUN apk upgrade --no-cache && apk add --no-cache python3 py3-pip patch
RUN python3 -m venv /opt/mailrise && /opt/mailrise/bin/pip install --no-cache-dir --upgrade pip setuptools

ADD https://github.com/YoRyan/mailrise/archive/60d485e2ae22ae09ddeac25565c48e3455a8c1a7.tar.gz /tmp/mailrise.tar.gz
COPY requirements.txt /tmp/requirements.txt
COPY patches/auth-failure.patch /tmp/auth-failure.patch
COPY patches/apprise-v2.patch /tmp/apprise-v2.patch
COPY patches/delivery-privacy.patch /tmp/delivery-privacy.patch
COPY patches/wheel-config.patch /tmp/wheel-config.patch
RUN echo "3eb147879b9a0b5c6e15cf38072dac1240a3485cce81ccc9c18e362c46a9e5b2  /tmp/mailrise.tar.gz" > /tmp/mailrise.sha256 \
    && sha256sum -c /tmp/mailrise.sha256 \
    && mkdir /tmp/mailrise-src \
    && tar -xzf /tmp/mailrise.tar.gz -C /tmp/mailrise-src --strip-components=1 \
    && patch -d /tmp/mailrise-src -p1 < /tmp/auth-failure.patch \
    && patch -d /tmp/mailrise-src -p1 < /tmp/apprise-v2.patch \
    && patch -d /tmp/mailrise-src -p1 < /tmp/delivery-privacy.patch \
    && patch -d /tmp/mailrise-src -p1 < /tmp/wheel-config.patch \
    && SETUPTOOLS_SCM_PRETEND_VERSION_FOR_MAILRISE=1.4.0.dev1 /opt/mailrise/bin/pip install --no-cache-dir --requirement /tmp/requirements.txt /tmp/mailrise-src \
    && /opt/mailrise/bin/pip check \
    && /opt/mailrise/bin/pip uninstall -y pip setuptools

FROM base AS runtime
# hadolint ignore=DL3018
RUN apk upgrade --no-cache && apk add --no-cache python3 ca-certificates \
    && addgroup -S -g 10001 mailrise \
    && adduser -S -u 10001 -G mailrise mailrise
COPY --from=build /opt/mailrise /opt/mailrise
COPY --from=build /tmp/mailrise-src/LICENSE.txt /usr/share/licenses/mailrise/LICENSE.txt
ARG VCS_REF=unknown
LABEL org.opencontainers.image.title="Mailrise" \
      org.opencontainers.image.description="Mailrise SMTP gateway image with Apprise 2 compatibility patches" \
      org.opencontainers.image.source="https://github.com/matwol/mailrise-image" \
      org.opencontainers.image.version="1.4.0.dev1" \
      org.opencontainers.image.revision="${VCS_REF}" \
      io.github.matwol.mailrise.upstream.revision="60d485e2ae22ae09ddeac25565c48e3455a8c1a7"
ENV PATH="/opt/mailrise/bin:${PATH}"
USER 10001:10001
EXPOSE 8025
ENTRYPOINT ["mailrise"]
CMD ["/etc/mailrise.conf"]
