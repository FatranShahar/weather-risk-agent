# Weather Risk Intelligence Agent

Chat agent that helps logistics analysts see which distribution hubs are most exposed to weather disruption, and why. Scope, KPI and design: [PLAN.md](PLAN.md). Decisions: [DECISIONS.md](DECISIONS.md).

## Notes / assumptions

- **Open-Meteo licensing:** the free Open-Meteo API is for non-commercial use. Production use for a company needs a licensing check (commercial plan or a self-hosted instance).
- Open-Meteo archive values are reanalysis model data, not station observations.
- FEMA NRI data: this product uses the Federal Emergency Management Agency's National Risk Index dataset but is not endorsed by FEMA.

## Limitations

- **The server is stateless.** The client sends the full conversation as plain text on every request, and earlier tool results are not kept. A follow-up answer can quote a number from an earlier answer (e.g. a score from the previous ranking), and the server can't check at runtime that it came from a tool. The eval can: its grounding check compares every decimal in an answer with the tool results of all turns in the conversation. Next step: a server-side session that stores tool results across turns, so runtime grounding and follow-ups don't need to re-call tools.
