# ADR 0001 — Layered modular monolith with a Core facade

- **Status:** Accepted
- **Date:** 2026-12-03

## Context

BitRoot must be API-first and UI-independent: the same intelligence will be used by a
CLI, an MCP server for AI agents, an HTTP API, and later desktop (Tauri), web (Next.js)
and mobile (React Native) apps. The team is small and the product is local-first.

## Decision

One Python package (`bitroot`) with four layers — `domain`, `storage`, `services`,
`interfaces` — and a `Core` facade that interfaces construct. Interfaces may only call
services through `Core`. Domain models are stdlib frozen dataclasses (no framework
dependency); one shared serializer defines the wire shape.

## Consequences

- New interfaces (FastAPI, MCP) are thin adapters; no logic is duplicated.
- Desktop/web/mobile apps will talk to the Core over the HTTP API (local daemon first),
  never by embedding logic — keeps the engine identical across platforms.
- No microservices, no message bus. Splitting a module out later is possible because
  boundaries are already explicit.
- When FastAPI arrives we may add Pydantic response schemas at the API edge; domain
  models stay framework-free.
