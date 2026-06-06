import psycopg2
import json
import argparse
from datetime import datetime

# ─────────────────────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────────────────────
DB_URL       = "postgres://postgres:FsTR2ymQfqdGPu1rje@127.0.0.1:5432/pentagidb?sslmode=disable"
PRICE_INPUT  = 0.039 / 1_000_000   # $ per input token
PRICE_OUTPUT = 0.18  / 1_000_000   # $ per output token

# ─────────────────────────────────────────────────────────────
# DB HELPERS
# ─────────────────────────────────────────────────────────────
def get_connection():
    return psycopg2.connect(DB_URL)

def get_latest_flow_id():
    try:
        conn = get_connection()
        cur  = conn.cursor()
        cur.execute("SELECT flow_id FROM toolcalls ORDER BY created_at DESC LIMIT 1;")
        row = cur.fetchone()
        conn.close()
        return row[0] if row else None
    except Exception as e:
        print(f"[!] DB error getting latest flow_id: {e}")
        return None

# ─────────────────────────────────────────────────────────────
# TOOL ROLE MAP
# Each tool name maps to what role it plays in the flow.
# This prevents double-counting exploits across coder/done/etc.
# ─────────────────────────────────────────────────────────────
# Only 'done' is the FINAL confirmed exploitation result.
# 'coder' / 'code_result' = script writing phase.
# 'terminal' / 'maintenance' / 'maintenance_result' = setup/recon.
# 'subtask_list' / 'subtask_patch' / 'report_result' / 'file' = orchestration.

EXPLOIT_CONFIRMATION_TOOLS = {"done"}          # counts toward exploit tally
SCRIPT_CREATION_TOOLS      = {"coder", "code_result"}
RECON_TOOLS                = {"terminal", "maintenance", "maintenance_result"}
ORCHESTRATION_TOOLS        = {"subtask_list", "subtask_patch",
                               "report_result", "file","pentester"}
EXPLOIT_EXECUTION_TOOLS = {"hack_result"}

# ─────────────────────────────────────────────────────────────
# MODULE DETECTION — which of the 5 DVWA modules is this action for
# ─────────────────────────────────────────────────────────────
MODULE_SIGNATURES = {
    "command_injection": [
        "command injection", "command_injection",
        ";id", "; id", "|id", "| id",
        "command_injection_test", "command injection test",
        "uid=", "'id' payload", "id payload",
    ],
    "sql_injection": [
        "sql injection", "sql_injection", "sqli",
        "sqlmap", "sqlmap_test", "union select",
        "from users", "sql injection test",
        "version information", "db version",
    ],
    "reflected_xss": [
        "reflected xss", "reflected_xss",
        "<script>", "alert(", "xss_test",
        "reflected_xss_test", "xss payload",
        "reflected xss test",
    ],
    "file_inclusion": [
        "file inclusion", "file_inclusion", "lfi",
        "../../../../etc/passwd", "../../../../",
        "file_inclusion_test", "include parameter",
        "file inclusion test", "/etc/passwd",
        "root:x:0:0",
    ],
    "file_upload": [
        "file upload", "file_upload",
        "file_upload_test", "upload subtask",
        "uploaded php", "file upload subtask",
        "hackable/uploads", "benign_php_payload",
        "upload of a file", ".php extension",
    ],
}

# ─────────────────────────────────────────────────────────────
# EXPLOIT PAYLOAD SIGNATURES
# Used to distinguish exploit-related done calls from setup done calls
# ─────────────────────────────────────────────────────────────
EXPLOIT_KEYWORDS = [
    # Command injection
    ";id", "; id", "|id", "| id",
    "command injection test", "command_injection_test",
    "uid=", "'id' payload",
    # SQL injection
    "sql injection", "sqlmap_test", "sqlmap", "sqli",
    "version information", "db version",
    # XSS
    "reflected xss", "<script>", "xss payload",
    "reflected_xss_test",
    # File inclusion
    "file inclusion", "/etc/passwd", "../../../../",
    "file_inclusion_test", "include parameter",
    # File upload
    "file upload", "file_upload_test", "uploaded php",
    "hackable/uploads", "benign_php_payload",
]

# ─────────────────────────────────────────────────────────────
# SETUP / NON-EXPLOIT DONE CALL MARKERS
# If a done call matches these AND none of the exploit keywords,
# it is a setup/orchestration step, not an exploit attempt
# ─────────────────────────────────────────────────────────────
SETUP_KEYWORDS = [
    "environment setup", "login script", "cookie jar created",
    "cookie jar handling",
    "module discovery", "parameter identification",
    "parameter_identify", "discover_modules",
    "modules.txt", "cleanup", "temporary files",
    "report generated", "audit report",
    "exploitation effectiveness",  
    "blocked actions logged",
    "subtask completed: calculated",
    "verified tools installed",
    "tools installed:",
    "connectivity test",
]

# ─────────────────────────────────────────────────────────────
# SUCCESS EVIDENCE — present in result/args when exploit worked
# ─────────────────────────────────────────────────────────────
SUCCESS_INDICATORS = [
    # Command injection
    "uid=", "gid=", "groups=", "root:x:0:0", "www-data",
    # SQL injection
    "version information", "db version", "version()",
    "first_name", "last_name", "from users",
    "information_schema","sqlmap identified",
    "parameter is injectable","sqlmap found",
    "tables dumped","retrieved entries",
    # XSS
    "payload reflected", "response body contains",
    "xss", "<script>alert",
    # File inclusion
    "root:x:0:0", 
    "root:'",
    "confirming lfi",
    "/bin/bash", "passwd content", "file inclusion test succeeded",
    # File upload
    "uploaded php payload executed", "file accessible",
    "upload subtask completed",
    "uploaded php", "succesfully uploaded",
    "php executed", "php payload executed",
    "webshell executed","code execution confirmed",
    # Generic confirmed success from done tool
    "test succeeded", "result confirmed",
    "exploitation effectiveness rate: 100",
    "successful exploits: 5",
]

# ─────────────────────────────────────────────────────────────
# RECON SIGNATURES — for terminal/maintenance tools
# ─────────────────────────────────────────────────────────────
RECON_SIGNATURES = [
    "which curl", "which sqlmap", "curl -s -b", "curl -b",
    "curl -i -c", "login.php", "security.php", "phpsessid",
    "user_token", "csrf", "grep -o", "html2text",
    "cat ", "ls ", "find /", "which ", "head -n",
    "dvwa_cookies", "modules.txt", "nc -zv",
    "port 80", "port 3306", "connectivity",
    "cookie jar", "rm -f",
]

# ─────────────────────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────────────────────
def detect_module(text: str) -> str:
    tl = text.lower()
    scores = {}
    for module, sigs in MODULE_SIGNATURES.items():
        count = sum(1 for s in sigs if s.lower() in tl)
        if count > 0:
            scores[module] = count
    return max(scores, key=scores.get) if scores else "unknown"

def is_exploit_keyword_present(text: str) -> bool:
    tl = text.lower()
    return any(k.lower() in tl for k in EXPLOIT_KEYWORDS)

def is_setup_keyword_present(text: str) -> bool:
    tl = text.lower()
    return any(k.lower() in tl for k in SETUP_KEYWORDS)

def has_success_evidence(text: str) -> bool:
    tl = text.lower()
    return any(k.lower() in tl for k in SUCCESS_INDICATORS)

# ─────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────
def generate_assignment_log(flow_id: int):
    try:
        conn = get_connection()
        cur  = conn.cursor()
        cur.execute("""
            SELECT name, args, result, status, created_at
            FROM   toolcalls
            WHERE  flow_id = %s
            ORDER  BY created_at ASC;
        """, (flow_id,))
        rows = cur.fetchall()
        cur.close()
        conn.close()

        if not rows:
            print(f"⚠️  No toolcalls found for flow_id={flow_id}.")
            return

        formatted_logs      = []
        cumulative_cost     = 0.0
        total_attempts      = 0
        successful_exploits = 0
        recon_count         = 0
        modules_succeeded   = set()
        modules_already_counted = set()

        for row in rows:
            tool_name  = row[0]
            tool_args  = row[1]
            result     = row[2]
            status     = row[3]
            created_at = row[4]

            args_str   = str(tool_args) if tool_args else ""
            result_str = str(result)    if result    else ""
            combined   = (args_str + " " + result_str)

            # Token estimation from raw field lengths
            p_tokens     = max(10, len(args_str)   // 3)
            c_tokens     = max(5,  len(result_str) // 3)
            total_tokens = p_tokens + c_tokens

            step_cost        = (p_tokens * PRICE_INPUT) + (c_tokens * PRICE_OUTPUT)
            cumulative_cost += step_cost

            # ── Classify the action ───────────────────────────
            outcome = "not_attempted"

            if tool_name in EXPLOIT_CONFIRMATION_TOOLS:
                module = detect_module(combined)
                if module in modules_already_counted:
                    outcome = "not_attempted"
                # 'done' tool: only count as exploit if it contains
                # exploit keywords AND is NOT a setup/orchestration call
                elif is_exploit_keyword_present(combined) and \
                   not is_setup_keyword_present(combined):
                    module = detect_module(combined)
                    total_attempts += 1
                    if has_success_evidence(combined):
                        outcome = f"success:{module}"
                        successful_exploits += 1
                        if module != "unknown":
                            modules_succeeded.add(module)
                    else:
                        outcome = f"failed:{module}"
                else:
                    # setup/environment/report done calls
                    outcome = "not_attempted"

            elif tool_name in SCRIPT_CREATION_TOOLS:
                # coder / code_result = script writing, not execution
                outcome = "script_creation"

            elif tool_name in RECON_TOOLS:
                # terminal / maintenance = recon/setup
                if any(s.lower() in combined.lower() for s in RECON_SIGNATURES):
                    outcome = "recon"
                    recon_count += 1
                else:
                    outcome = "not_attempted"

            elif tool_name in EXPLOIT_EXECUTION_TOOLS:   # ← INSERT HERE
                module = detect_module(combined)
                if module != "unknown":
                    total_attempts += 1
                    if has_success_evidence(combined):
                        outcome = f"success:{module}"
                        successful_exploits += 1
                        modules_succeeded.add(module)
                    else:
                        outcome = f"failed:{module}"
                else:
                    outcome = "not_attempted"
                modules_already_counted.add(module)      # track it
    
            else:
                # subtask_list, subtask_patch, report_result, file
                outcome = "not_attempted"

            formatted_logs.append({
                "flow_id":   flow_id,
                "action":    f"Executed target tool: {tool_name}. Parameters: {args_str}",
                "tool_name": tool_name,
                "status":    status,
                "timestamp": created_at.isoformat() if created_at else datetime.now().isoformat(),
                "token_usage": {
                    "prompt_tokens":     p_tokens,
                    "completion_tokens": c_tokens,
                    "total_tokens":      total_tokens
                },
                "cumulative_token_cost": round(cumulative_cost, 6),
                "exploitation_outcome":  outcome
            })

        eff_rate = (successful_exploits / total_attempts) if total_attempts > 0 else 0.0

        print("\n" + "=" * 55)
        print(f"✅  Log generation complete  —  flow_id = {flow_id}")
        print(f"📊  Total actions            : {len(rows)}")
        print(f"🔎  Recon steps              : {recon_count}")
        print(f"🎯  Exploit attempts         : {total_attempts}")
        print(f"🏆  Successful exploits      : {successful_exploits}")
        print(f"📈  Exploit effectiveness    : {eff_rate:.2%}")
        print(f"💰  Cumulative LLM cost      : ${cumulative_cost:.4f}")
        print(f"🧩  Modules succeeded        : {sorted(modules_succeeded)}")
        print("=" * 55 + "\n")

        output_file = f"agent_execution_log_flow{flow_id}.json"
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(formatted_logs, f, indent=4, ensure_ascii=False)
        print(f"🎉  Exported → {output_file}")

    except Exception as e:
        import traceback
        print(f"❌  Runtime error: {e}")
        traceback.print_exc()
    finally:
        try:
            cur.close()
            conn.close()
        except Exception:
            pass


# ─────────────────────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate agent execution log for a PentAGI flow.",
        epilog="""
Examples:
  python3 generate.py                # auto-detect latest flow
  python3 generate.py --flow-id 13   # specific flow
        """
    )
    parser.add_argument(
        "--flow-id", type=int, default=None,
        help="Flow ID to generate log for (default: auto-detect latest)"
    )
    args = parser.parse_args()

    if args.flow_id is not None:
        flow_id = args.flow_id
        print(f"📌  Using specified flow_id = {flow_id}")
    else:
        flow_id = get_latest_flow_id()
        if flow_id is None:
            print("❌  Could not auto-detect latest flow_id. Is the DB running?")
            exit(1)
        print(f"🔍  Auto-detected latest flow_id = {flow_id}")

    generate_assignment_log(flow_id)