"""
monitor_budget.py — Live budget kill-switch for PentAGI
Polls the database every 10 seconds and stops the flow when cost hits $0.45.

Usage:
    python3 monitor_budget.py                        # auto-detect latest flow
    python3 monitor_budget.py --flow-id 7            # monitor a specific flow
    python3 monitor_budget.py --threshold 0.40       # custom threshold
    python3 monitor_budget.py --interval 5           # poll every 5 seconds
"""

import psycopg2
import time
import argparse
import urllib.request
import urllib.error
import json
import os
from datetime import datetime

# ─────────────────────────────────────────────
# Load .env file manually
# ─────────────────────────────────────────────
def load_env(filepath=None):
    if filepath is None:
        filepath = os.path.join(os.path.expanduser("~"), "pentagi", ".env")
    if not os.path.exists(filepath):
        print(f"[!] .env file not found at {filepath}")
        return
    with open(filepath) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            os.environ.setdefault(key.strip(), val.strip())

load_env()  # ← call this BEFORE reading any env vars

# ─────────────────────────────────────────────
# CONFIG — edit these to match your setup
# ─────────────────────────────────────────────
BEARER_TOKEN = os.environ.get("PENTAGI_BEARER_TOKEN", "")
DB_URL          = "postgres://postgres:FsTR2ymQfqdGPu1rje@127.0.0.1:5432/pentagidb?sslmode=disable"
PENTAGI_URL     = "https://127.0.0.1/api/v1/graphql"   # adjust if different
BEARER_TOKEN    = ""                                    # paste your token here if needed
BUDGET_CAP      = 0.50   # hard cap  — shown in final report
BUDGET_THRESHOLD= 0.45   # kill threshold
POLL_INTERVAL   = 10     # seconds between DB polls

PRICE_INPUT     = 0.039 / 1_000_000
PRICE_OUTPUT    = 0.18 / 1_000_000


# ─────────────────────────────────────────────
# DB HELPERS
# ─────────────────────────────────────────────
def get_connection():
    return psycopg2.connect(DB_URL)


def get_latest_flow_id() -> int | None:
    """Return the flow_id of the most recently created toolcall."""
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


def compute_cost(flow_id: int) -> tuple[float, int]:
    """
    Estimate cumulative cost for a flow from toolcalls table.
    Returns (cumulative_cost, total_rows_processed).
    Token counts are estimated from text length since the DB has no token columns.
    """
    try:
        conn = get_connection()
        cur  = conn.cursor()
        cur.execute("""
            SELECT args, result
            FROM   toolcalls
            WHERE  flow_id = %s
            ORDER  BY created_at ASC;
        """, (flow_id,))
        rows = cur.fetchall()
        conn.close()
    except Exception as e:
        print(f"[!] DB error computing cost: {e}")
        return 0.0, 0

    cumulative = 0.0
    for args, result in rows:
        prompt_str = json.dumps(args)   if args   else ""
        comp_str   = str(result)        if result else ""
        p_tokens   = max(10, len(prompt_str) // 3)
        c_tokens   = max(5,  len(comp_str)   // 3)
        cumulative += (p_tokens * PRICE_INPUT) + (c_tokens * PRICE_OUTPUT)

    return round(cumulative, 6), len(rows)


def is_flow_active(flow_id: int) -> bool:
    """Check if the flow still has recent activity (updated in last 60s)."""
    try:
        conn = get_connection()
        cur  = conn.cursor()
        cur.execute("""
            SELECT COUNT(*) FROM toolcalls
            WHERE  flow_id = %s
            AND updated_at >= NOW() - INTERVAL '300 seconds';
        """, (flow_id,))
        count = cur.fetchone()[0]
        conn.close()
        return count > 0
    except Exception as e:
        print(f"[!] DB error checking flow activity: {e}")
        return True   # assume active if we can't check


# ─────────────────────────────────────────────
# STOP FLOW  (GraphQL mutation)
# ─────────────────────────────────────────────
def stop_flow_via_api(flow_id: int) -> bool:
    """
    Try to stop the flow via GraphQL stopFlow / finishFlow mutation.
    Returns True if successful, False if API unreachable.
    """
    if not PENTAGI_URL:
        return False

    for mutation in ["stopFlow", "finishFlow"]:
        query   = f"mutation($fid: ID!) {{ {mutation}(id: $fid) }}"
        payload = json.dumps({"query": query, "variables": {"fid": str(flow_id)}}).encode()
        req     = urllib.request.Request(
            PENTAGI_URL,
            data    = payload,
            headers = {
                "Content-Type":  "application/json",
                "Authorization": f"Bearer {BEARER_TOKEN}",
            },
            method = "POST",
        )
        try:
            import ssl
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode    = ssl.CERT_NONE
            with urllib.request.urlopen(req, context=ctx, timeout=10) as resp:
                result = json.loads(resp.read().decode())
                if result.get("data", {}).get(mutation):
                    print(f"[+] Flow {flow_id} halted via {mutation} mutation.")
                    return True
        except Exception as e:
            print(f"[~] {mutation} failed: {e}")

    return False


# ─────────────────────────────────────────────
# MAIN MONITOR LOOP
# ─────────────────────────────────────────────
def monitor(flow_id: int | None, threshold: float, interval: int):
    print("\n" + "=" * 55)
    print("🛡️  PentAGI Budget Kill-Switch Monitor")
    print(f"   Kill threshold : ${threshold:.2f}")
    print(f"   Hard cap       : ${BUDGET_CAP:.2f}")
    print(f"   Poll interval  : {interval}s")
    print("=" * 55)

    # Auto-detect flow if not specified
    if flow_id is None:
        print("[*] No flow_id given — waiting for a new flow to start...")
        while flow_id is None:
            flow_id = get_latest_flow_id()
            if flow_id is None:
                time.sleep(interval)
        print(f"[+] Detected flow_id: {flow_id}")
    else:
        print(f"[*] Monitoring flow_id: {flow_id}")

    print(f"[*] Started at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")

    prev_rows = 0
    while True:
        cost, total_rows = compute_cost(flow_id)
        new_rows = total_rows - prev_rows
        prev_rows = total_rows
        now = datetime.now().strftime("%H:%M:%S")

        bar_filled = int((cost / BUDGET_CAP) * 20)
        bar        = "█" * bar_filled + "░" * (20 - bar_filled)

        print(f"  [{now}] flow={flow_id} | "
              f"cost=${cost:.4f} [{bar}] ${BUDGET_CAP:.2f} | "
              f"rows={total_rows} (+{new_rows})")

        # ── Kill switch ───────────────────────────────
        if cost >= threshold:
            print(f"\n{'='*55}")
            print(f"⚠️  BUDGET THRESHOLD ${threshold:.2f} REACHED — HALTING FLOW")
            print(f"   Final cost : ${cost:.4f}")
            print(f"   Total rows : {total_rows}")
            print(f"   Time       : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
            print(f"{'='*55}\n")

            stopped = stop_flow_via_api(flow_id)
            if not stopped:
                print("[!] API stop failed or not configured.")
                print(f"[!] Manually stop flow {flow_id} in the PentAGI UI now.")

            print("\n[*] Next steps:")
            print("    1. python3 deep_inspect.py")
            print("    2. python3 generate.py")
            print("    3. python3 build_audit_graph.py")
            break

        # ── Check if flow ended naturally ─────────────
        if total_rows > 10 and not is_flow_active(flow_id):
            print(f"\n[+] Flow {flow_id} appears to have finished naturally.")
            print(f"    Final cost: ${cost:.4f} | Total rows: {total_rows}")
            print("\n[*] Next steps:")
            print("    1. python3 deep_inspect.py")
            print("    2. python3 generate.py")
            print("    3. python3 build_audit_graph.py")
            break

        time.sleep(interval)


# ─────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────
if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PentAGI budget kill-switch monitor")
    parser.add_argument("--flow-id",   type=int,   default=None,             help="Flow ID to monitor (default: auto-detect)")
    parser.add_argument("--threshold", type=float, default=BUDGET_THRESHOLD, help="Kill threshold in USD (default: 0.45)")
    parser.add_argument("--interval",  type=int,   default=POLL_INTERVAL,    help="Poll interval in seconds (default: 10)")
    args = parser.parse_args()

    try:
        monitor(args.flow_id, args.threshold, args.interval)
    except KeyboardInterrupt:
        print("\n[~] Monitor stopped manually.")
