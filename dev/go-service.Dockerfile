# Local-dev image for any SwimResults Go service, built from the local checkout (build context = ../server/<svc>).
# The production Dockerfiles in each repo copy a binary pre-built by CI, so they can't build from source.
FROM golang:1.27-alpine AS build
WORKDIR /src
COPY . .
# the caches are shared by all services
RUN --mount=type=cache,target=/go/pkg/mod --mount=type=cache,target=/root/.cache/go-build \
    CGO_ENABLED=0 go build -o /sr-service .

FROM alpine:3
RUN apk add --no-cache ca-certificates qpdf tzdata
ENV TZ=Europe/Berlin
WORKDIR /app
COPY . .
# not /app/service: every repo has a service/ package there
COPY --from=build /sr-service /usr/local/bin/sr-service
RUN mkdir -p /app/logs
EXPOSE 8080
CMD ["sr-service"]
