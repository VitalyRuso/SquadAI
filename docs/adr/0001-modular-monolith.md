# ADR 0001 — Modular monolith and outbound workers

Status: proposed

Use one FastAPI gateway, SQLite WAL, static web/PWA, and outbound authenticated worker sessions. Heavy inference, image generation and isolated tools execute on workers. Keep scheduler leadership single-process initially. Avoid Redis, Kubernetes and cross-WAN tensor parallelism until measured needs justify them.

Consequences: simple Pi deployment; gateway is a single point of failure; durable storage and recovery tests mandatory. Worker protocol can evolve independently of inference backends. Direct-LAN prototype is not the final trust model.
