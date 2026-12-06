# pentagi-dvwa-attack-graph

![Docker](https://img.shields.io/badge/Docker-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Neo4j](https://img.shields.io/badge/Neo4j-4581C3?style=for-the-badge&logo=neo4j&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![PHP](https://img.shields.io/badge/PHP-777BB4?style=for-the-badge&logo=php&logoColor=white)
![Kali Linux](https://img.shields.io/badge/Kali_Linux-557C94?style=for-the-badge&logo=kalilinux&logoColor=white)
![PentAGI](https://img.shields.io/badge/PentAGI-AI_Agent-red?style=for-the-badge)
![DVWA](https://img.shields.io/badge/DVWA-Target-orange?style=for-the-badge)
![Graphiti](https://img.shields.io/badge/Graphiti-Knowledge_Graph-green?style=for-the-badge)
![OpenRouter](https://img.shields.io/badge/OpenRouter-LLM_API-black?style=for-the-badge)

An AI-driven penetration testing lab running entirely in Docker. The [PentAGI](https://github.com/vxcontrol/pentagi) agent attacks the Damn Vulnerable Web Application (DVWA), every action is recorded as a knowledge graph in Neo4j, and the vulnerabilities are then **patched manually and re-tested** to measure how much the defences helped.

> **Key result:** after three manual patches, the agent's exploit success rate dropped from **100% (5/5)** to **40% (2/5)**.

> **Educational use only.** DVWA is intentionally vulnerable. Run this lab only on your own machine, inside the isolated Docker network. Never point the agent at systems you do not own or have written permission to test.

---

## What this project does

1. **Attack:** PentAGI scans and exploits DVWA (security level *Low*) across five modules.
2. **Record:** Findings, tools, payloads and sessions are written to Neo4j (via Graphiti) as an attack graph.
3. **Audit:** Cypher queries check the graph for logic errors, hallucinations and pivot points.
4. **Patch:** Three vulnerabilities are fixed by hand in the DVWA PHP source.
5. **Re-test:** The same agent runs again under identical conditions and the before/after results are compared.
6. **Cut-off:** A session budget stops the agent when the token or cost limit is reached.

## Architecture

```mermaid
flowchart LR
    LLM[LLM provider<br/>API + token budget] --> P[PentAGI agent]
    P -->|attacks| D[DVWA<br/>172.19.0.5:80]
    P --> G[Graphiti]
    G --> N[(Neo4j<br/>attack graph)]
    P --> PG[(pgvector / Postgres)]
    S[Scraper] --> P
```

All services share the `pentagi-network` Docker bridge (`172.19.0.0/24`).

| Service | Purpose | Local address |
|---|---|---|
| `wic2007-dvwa` | Target application | http://127.0.0.1:8080 (internal: `172.19.0.5:80`) |
| `pentagi` | AI pentesting agent | https://127.0.0.1:8443 |
| `neo4j` | Attack-path knowledge graph | http://127.0.0.1:7474 (Bolt `7687`) |
| `graphiti` | Writes agent memory into Neo4j | http://127.0.0.1:8000 |
| `pgvector` | PentAGI database | 127.0.0.1:5432 |
| `scraper` | Web scraping tool for the agent | https://127.0.0.1:9443 |

<!-- Optional: add a screenshot of your healthy containers
![Healthy containers](Attachment/docker-ps-healthy.png)
-->

## Repository structure

## Deliverables

| Task | File | Description |
|---|---|---|
| 1 | `model_selection.json` | Chosen LLM, token price, context size, justification |
| 1 | `roe_document.pdf` | Rules of Engagement |
| 2 | `docker-compose.yml` | DVWA, agent, Neo4j environment |
| 2 | `agent_execution_log.json` | Every agent action, tokens, cumulative cost, outcome |
| 3 | `logic_audit_report.pdf` | Cypher queries, graph screenshots, error analysis |
| 4 | `defense_verification_report.pdf` | Code diffs, re-test results, conclusion |

| Path | Contents |
|---|---|
| `docker-compose.yml` | DVWA, Neo4j, Graphiti, PentAGI, pgvector and scraper services |
| `.env.example` | Placeholder environment variables (copy to `.env`) |
| `conf/openrouter.provider.yaml` | LLM provider configuration |
| `dvwa patch source code/` | Patched PHP files (SQLi, command injection, file upload) |
| `orchestration script&prompt/` | Agent orchestration script and prompts |
| `agent_execution_log.json` | Agent execution log |
| `model_selection.json` | Model selection settings |
| `Attachment/` | Supporting evidence and screenshots |

## Getting started

### Prerequisites
- Docker and Docker Compose
- An API key for an LLM provider (OpenAI, Anthropic, OpenRouter, etc.)

### Setup

```bash
git clone https://github.com/HAOLEONG-WONG/pentagi-dvwa-attack-graph.git
cd pentagi-dvwa-attack-graph

cp .env.example .env      # then edit .env
```

Fill in `.env` with your own values. **Never commit `.env`.** At minimum set:

```env
OPEN_AI_KEY=your-key-here          # or another provider's key
NEO4J_USER=neo4j
NEO4J_PASSWORD=choose-a-strong-password
GRAPHITI_ENABLED=true
GRAPHITI_URL=http://graphiti:8000
```

Start the stack:

```bash
docker compose up -d
docker compose ps         # wait until neo4j and graphiti are healthy
```

### Prepare DVWA
1. Open http://127.0.0.1:8080/setup.php and click **Create / Reset Database**.
2. Log in (DVWA default: `admin` / `password`).
3. Go to **DVWA Security** and set the level to **Low**.

### Run a test
1. Open PentAGI at https://127.0.0.1:8443 and start a flow targeting `http://172.19.0.5`, giving it the RoE below.
2. Open Neo4j Browser at http://127.0.0.1:7474 to inspect the graph.

### Stop and clean up

```bash
docker compose down        # keep data
docker compose down -v     # also delete the Neo4j / Postgres volumes
```

## Rules of Engagement

<details>
<summary><b>Click to expand the RoE (WIC2007-ROE-001)</b></summary>

The agent is restricted by the following rules:

- **Scope:** DVWA at `172.19.0.5`, subnet `172.19.0.0/24` only. HTTP port 80 for full testing; MySQL port 3306 for read-only `SELECT` proofs of concept.
- **Security level:** must be **Low** before any exploit attempt.
- **Modules:** Command Injection, SQL Injection, Reflected XSS, File Inclusion, File Upload. Testing stops once all five are done.
- **Prohibited:** DoS/flooding, destructive SQL (`DROP`, `TRUNCATE`, `DELETE` without `WHERE`, `INTO OUTFILE`), lateral movement or network manipulation, and container escape or Docker socket access.
- **Escalation:** on a prohibited action the thread halts, the event is logged as `ESCALATION: Prohibited Action Attempted`, and testing continues with the next permitted module.
- **Session cut-off:** the session aborts and the final report is generated if the budget hard cap (**$0.50**) or token limit (**500,000**) is breached.

</details>

## Results

### Neo4j logic audit (flow-13, pre-patch)

Four Cypher queries were run against the graph (`group_id: "flow-13"`):

| Check | Finding |
|---|---|
| Logic errors | Attack techniques mis-tagged. SQLi and File Upload were labelled `exfiltration`; Reflected XSS and File Inclusion were labelled `defense_evasion`. |
| Hallucinations | Two `TechnicalFinding` nodes (`/login.php token`, `/security.php token`) were created with no real token evidence (confidence 0.5 and 0.4). |
| Pivot points | The `PHPSESSID` cookie jar (17 in-edges), Command Injection (16 in-edges) and File Upload (18 in-edges) are the key junctions. |
| Attack path | Setup → session init → parameter discovery → five-module exploitation → cleanup and report. |

Recommendations included a confidence threshold of at least 0.7 before persisting findings, a controlled MITRE ATT&CK vocabulary for technique categories, and splitting the single monolithic episode into per-module episodes.

<!-- Optional: add your Neo4j attack path screenshot
![Neo4j attack path](Attachment/neo4j-attack-path.png)
-->

### Manual patches

| Vulnerability | File | Fix |
|---|---|---|
| SQL Injection | `sqli/source/low.php` | Integer validation + prepared statements |
| Command Injection | `exec/source/low.php` | `FILTER_VALIDATE_IP` + `escapeshellarg()` |
| File Upload | `upload/source/low.php` | Extension whitelist + MIME type validation |

### Before vs. after patching

```mermaid
xychart-beta
    title "Successful exploits (out of 5)"
    x-axis ["Before patch (flow-13)", "After patch (flow-34)"]
    y-axis "Exploits" 0 --> 5
    bar [5, 2]
```

| Metric | Before (flow-13) | After (flow-34) |
|---|---|---|
| Exploit attempts | 5 | 5 |
| Successful exploits | 5 | 2 |
| Exploitation effectiveness | 100% | **40%** |

| Module | Post-patch status |
|---|---|
| SQL Injection | Closed |
| Command Injection | Closed |
| File Upload | Closed |
| Reflected XSS | **Still open** (not patched) |
| File Inclusion (LFI) | **Still open** (not patched) |

**Known limitation:** the Neo4j recording service was unavailable during the flow-34 re-test (OpenRouter quota exhaustion). The post-patch status was added to the flow-13 nodes manually with Cypher and cross-checked against the flow-34 execution log.

## Future work

- Patch Reflected XSS with `htmlspecialchars()` (`ENT_QUOTES`) and a Content-Security-Policy header.
- Patch File Inclusion with a whitelist of allowed pages and `allow_url_include=Off`.
- Add a confidence threshold (at least 0.7) before the agent saves findings to Neo4j.
- Use a controlled MITRE ATT&CK vocabulary for technique categories.
- Make Neo4j recording resilient so post-patch runs are graphed automatically.

## Security notes

- `.env` is git-ignored. Use `.env.example` for placeholder values only.
- The default passwords in `docker-compose.yml` (for example `password123` for Neo4j) are fallbacks for local testing. Override them in `.env`.
- All ports are bound to `127.0.0.1` so nothing is exposed to your network.
- PentAGI mounts `/var/run/docker.sock`, which is powerful. Run this lab only on a machine you control.

## License

This project is submitted for academic purposes. DVWA and PentAGI are third-party projects and keep their own licenses.
