FROM rust:1.100-bookworm AS builder
WORKDIR /build
COPY Cargo.toml Cargo.lock ./
COPY src ./src
RUN cargo build --release --locked
FROM debian:bookworm-slim
COPY --from=builder /build/target/release/skycrawler /usr/local/bin/skycrawler
USER 65532:65532
ENTRYPOINT ["skycrawler"]
CMD ["--help"]
