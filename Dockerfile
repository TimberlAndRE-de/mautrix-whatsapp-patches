FROM golang:1.27.5-alpine3.25@sha256:8a75a689dd0c842764e6df05ff6d8a06fd2c2824f3668352f747bef28e6b39fa AS build
COPY recipe/builder.lock /builder.lock
RUN apk add --no-cache git ca-certificates build-base su-exec olm-dev bash tar sed grep && \
    apk info -v | sort >/installed && diff /builder.lock /installed
WORKDIR /src
COPY wa/go.mod wa/go.sum wa/
COPY mx/go.mod mx/go.sum mx/
ENV GOTOOLCHAIN=local
RUN (cd mx && go mod download) && (cd wa && go mod download)
COPY mx/ mx/
COPY wa/ wa/
COPY verify.sh upstream.lock.json ./
COPY recipe/notices.sha256 recipe/
RUN --mount=type=cache,target=/root/.cache/go-build \
    sha256sum -c recipe/notices.sha256 && \
    bash verify.sh /out && \
    go version -m /out > /modules && grep -F '../mx' /modules && \
    (cd wa && go mod vendor -o /src/wa/vendor)
COPY recipe/ recipe/
RUN cmp recipe/LICENSE wa/LICENSE && test -s wa/vendor/modules.txt && test -s recipe/NOTICES.md && \
    tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -cf /source.tar wa mx recipe upstream.lock.json verify.sh -C /usr/local go/src go/LICENSE go/PATENTS go/VERSION && \
    gzip -n /source.tar

FROM alpine:3.25@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e
ENV UID=1337 GID=1337
COPY recipe/runtime.lock /runtime.lock
RUN apk add --no-cache ffmpeg su-exec ca-certificates olm bash jq curl yq-go lottieconverter && \
    apk info -v | sort >/installed && diff /runtime.lock /installed
COPY --from=build /out /usr/bin/mautrix-whatsapp
COPY --from=build --chmod=755 /src/wa/docker-run.sh /docker-run.sh
COPY --from=build /source.tar.gz /usr/share/mautrix-whatsapp/
COPY recipe/LICENSE.md recipe/NOTICES.md wa/LICENSE wa/LICENSE.exceptions /usr/share/mautrix-whatsapp/
COPY mx/LICENSE /usr/share/mautrix-whatsapp/MPL-2.0
VOLUME /data
CMD ["/docker-run.sh"]
