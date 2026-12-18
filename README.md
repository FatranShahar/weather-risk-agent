# Weather Risk Intelligence Agent

Chat agent that helps logistics analysts see which distribution hubs are most exposed to weather disruption, and why. Scope, KPI and design: [PLAN.md](PLAN.md). Decisions: [DECISIONS.md](DECISIONS.md).

## Notes / assumptions

- **Open-Meteo licensing:** the free Open-Meteo API is for non-commercial use. Production use for a company needs a licensing check (commercial plan or a self-hosted instance).
- Open-Meteo archive values are reanalysis model data, not station observations.
- FEMA NRI data: this product uses the Federal Emergency Management Agency's National Risk Index dataset but is not endorsed by FEMA.
