
# ADR-001: Initial Project Architecture

## Status
Accepted

## Date
2026-12-04

## Context
CHA-BAGAN OPS AI is an evidence-first,
human-controlled Agentic AI incident
commander for a microservices environment.

The system needs independent frontend,
backend, domain logic, infrastructure
and testing components.

## Decisions

1. Frontend: React + TypeScript + Vite.
2. Backend: Python + FastAPI + Pydantic.
3. Database: PostgreSQL.
4. Database migrations: Alembic.
5. Local infrastructure: Docker Compose.
6. Architecture: Hexagonal Architecture.
7. AI: Provider-neutral LLM adapter
   with deterministic fallback.
8. Safety: Human approval and application-
   enforced guardrails.

## Consequences

- Frontend and backend can be developed
  independently.
- Domain logic remains separate from
  external frameworks.
- Infrastructure can be tested locally.
- Future integrations use defined ports
  and adapters.
