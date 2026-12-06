# Agent architecture

Start with [Architecture](../ARCHITECTURE.md), the [module map](../modules/README.md)
and the relevant [ADRs](../adr/README.md). Keep command and TUI entry points
thin while sharing storage, routing and runtime behavior. Changes across the
service boundary must preserve validation, rollback and permissions.
