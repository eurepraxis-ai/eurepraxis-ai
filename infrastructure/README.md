# Infrastructure

Phase 1 runs from the root `compose.yaml`. This directory holds the per-service
configuration those containers mount, and the deployment manifests that arrive
in later phases.

| Directory | Contents |
|---|---|
| `docker/` | Service Dockerfiles for the Rust and Python images |
| `mongodb/` | Index definitions and migrations for research entities, evidence and provenance |
| `redis/` | Cache, rate-limit and temporary-state configuration |
| `observability/` | OpenTelemetry collector, Prometheus scrape config, Grafana dashboards |

Observability is designed in from day one, not retrofitted: research agents fail
in complicated ways, and the trace must reach from a research id all the way
to the evidence generated. See [docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md) §9.
