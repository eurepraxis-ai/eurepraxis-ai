# The research CLI. Python workers are invoked with `uv` on the host or in the API image.
FROM rust:1.85-bookworm AS build
WORKDIR /src
COPY . .
RUN cargo build --release -p eurepraxis-cli

FROM debian:bookworm-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY --from=build /src/target/release/eurepraxis /usr/local/bin/eurepraxis
ENTRYPOINT ["eurepraxis"]
