# Orchestration Script & Prompt (WONG HAO LEONG 24004613)

## Workflow Overview

This folder contains the orchestration components for the DVWA automated 
security audit agent (WIC2007 Task 2).

## Files

| File | Purpose |
|------|---------|
| `prompt_Flow13&34_(before&after patch).txt` | System prompt injected into PentAGI flow. Contains RoE, scope, auth steps, and reporting format. |
| `monitor_budget.py` | Live budget kill-switch. Polls PostgreSQL every 10s, halts flow at $0.45 threshold. |
| `generate.py` | Post-run log generator. Extracts toolcall history and produces audit report. |

## How It Works

### 1. Flow Creation
A new flow is created manually in the PentAGI UI with the system prompt 
from `prompt_Flow13&34_...txt`. PentAGI handles agent orchestration 
internally.

### 2. Neo4j Integration
PentAGI writes agent reasoning nodes to Neo4j **automatically** via the 
Docker Compose network link — no separate script required. Each tool call, 
decision, and result is persisted as a graph node in real time.

### 3. Budget Monitoring
While the flow runs:
```bash
python3 monitor_budget.py                    # auto-detect latest flow
python3 monitor_budget.py --flow-id 7        # monitor a specific flow
python3 monitor_budget.py --threshold 0.40   # custom threshold
python3 monitor_budget.py --interval 5       # poll every 5 seconds
```
- Polls `toolcalls` table every 10 seconds
- Estimates cumulative cost: input @ $0.039/1M, output @ $0.18/1M
- Triggers `stopFlow` GraphQL mutation if threshold is reached
- Token counts estimated at 1 token per 3 characters (PentAGI DB 
  does not expose raw token counts)

### 4. Post-Run Report
Once the flow completes or is halted:
```bash
python3 generate.py                # auto-detect latest flow
python3 generate.py --flow-id 13   # specific flow
```
Extracts the full toolcall log and calculates exploitation effectiveness rate.

## Budget Controls

| Parameter | Value |
|-----------|-------|
| Hard cap | $0.50 |
| Kill-switch threshold | $0.45 |
| Poll interval | 10 seconds |
| Model input cost | $0.039 / 1M tokens |
| Model output cost | $0.18 / 1M tokens |

## Exploitation Effectiveness Rate

Calculated as: **(successful exploits / total attempts) × 100%**

Results are printed at the end of the generate.py output and included 
in the final audit report.
