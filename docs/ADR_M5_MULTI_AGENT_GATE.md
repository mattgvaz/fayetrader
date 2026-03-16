# ADR: M5 Multi-Agent Gate

Status: `accepted`
Date: 2026-03-10

## Context
- M1-M4 established a stable single-orchestrator architecture with persistent audit/replay/chat/learning foundations.
- M5 now has versioned strategy scoring, guarded model updates, and rollback support.
- The open decision is whether to switch from single-orchestrator to multi-agent control flow after M5.

## Decision
- Keep a single orchestrator as the primary runtime architecture for the POC.
- Revisit multi-agent or hybrid orchestration after the POC is complete.

## Alternatives Considered
1. Keep single orchestrator as primary runtime architecture through the POC.
2. Move to hybrid architecture: deterministic orchestrator plus specialized reasoning agents.
3. Move to fully multi-agent runtime orchestration.

## Consequences
- Positive:
  - keeps risk controls deterministic during the POC.
  - minimizes migration and debugging overhead while core trading, replay, and learning loops stabilize.
- Negative:
  - delays evaluation of specialized agent decomposition until after the POC.
  - may leave some reasoning workflows less modular in the short term.

## Revisit Trigger
- Re-open this decision after the POC, using measured results from paper trading, replay quality, and M5 learning stability.
