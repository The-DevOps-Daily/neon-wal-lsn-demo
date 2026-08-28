#!/usr/bin/env python3
"""Watch the WAL become the database.

Runs the full sequence from the companion post:

1. Create a table and insert 1,000 rows, recording the LSN before and after.
2. Delete everything (the "mistake").
3. Create a branch pointed at the pre-delete LSN via the Neon API, timed.
4. Connect to the branch and verify all 1,000 rows are back.
5. Clean up: delete the branch and drop the demo table.

Needs three environment variables (see .env.example):
  DATABASE_URL   connection string for the branch to run the demo on
  NEON_API_KEY   an API key from the Neon console
  NEON_PROJECT   the project id (e.g. curly-tree-13398504)
"""

import json
import os
import sys
import time
import urllib.parse
import urllib.request

import pg8000.native

API = "https://console.neon.tech/api/v2"


def connect(host: str, p) -> pg8000.native.Connection:
    return pg8000.native.Connection(
        p.username, host=host, database=p.path[1:], password=p.password, ssl_context=True
    )


def run(con: pg8000.native.Connection, sql: str):
    rows = con.run(sql)
    print(f">> {sql}")
    for row in rows or []:
        print("  ", *row)
    return rows


def api(key: str, method: str, path: str, body: dict | None = None) -> dict:
    req = urllib.request.Request(
        f"{API}{path}",
        data=json.dumps(body).encode() if body else None,
        method=method,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as resp:
        raw = resp.read()
    return json.loads(raw) if raw else {}


def main() -> None:
    url = os.environ.get("DATABASE_URL")
    key = os.environ.get("NEON_API_KEY")
    project = os.environ.get("NEON_PROJECT")
    if not (url and key and project):
        sys.exit("Set DATABASE_URL, NEON_API_KEY and NEON_PROJECT (see .env.example)")

    p = urllib.parse.urlparse(url)
    con = connect(p.hostname, p)

    # Which branch are we on? Needed as the parent for the rescue branch.
    branches = api(key, "GET", f"/projects/{project}/branches")["branches"]
    default = next(b for b in branches if b.get("default"))
    print(f"Running on project {project}, default branch {default['id']}\n")

    print("--- 1. make some history ---")
    run(con, "CREATE TABLE IF NOT EXISTS lsn_demo(id serial PRIMARY KEY, note text, at timestamptz DEFAULT now())")
    run(con, "TRUNCATE lsn_demo")
    before = run(con, "SELECT pg_current_wal_insert_lsn()")[0][0]
    run(con, "INSERT INTO lsn_demo(note) SELECT 'row ' || g FROM generate_series(1,1000) g")
    good = run(con, "SELECT pg_current_wal_insert_lsn()")[0][0]
    run(con, f"SELECT pg_size_pretty(pg_wal_lsn_diff('{good}','{before}')) AS wal_generated")

    print("\n--- 2. the mistake ---")
    run(con, "DELETE FROM lsn_demo")
    run(con, "SELECT count(*) FROM lsn_demo")

    print(f"\n--- 3. branch back to {good} ---")
    t0 = time.time()
    resp = api(key, "POST", f"/projects/{project}/branches", {
        "branch": {"name": f"before-the-delete-{int(t0)}", "parent_id": default["id"], "parent_lsn": good},
        "endpoints": [{"type": "read_write"}],
    })
    dt = time.time() - t0
    branch = resp["branch"]
    endpoint = resp["endpoints"][0]
    print(f"branch {branch['id']} at parent_lsn {branch['parent_lsn']} created in {dt:.2f}s")

    print("\n--- 4. verify on the branch ---")
    t0 = time.time()
    bcon = connect(endpoint["host"], p)
    print(f"first connection (cold compute): {time.time() - t0:.2f}s")
    run(bcon, "SELECT count(*) FROM lsn_demo")
    run(bcon, "SELECT note FROM lsn_demo ORDER BY id LIMIT 3")
    bcon.close()

    print("\n--- 5. clean up ---")
    api(key, "DELETE", f"/projects/{project}/branches/{branch['id']}")
    print(f"deleted branch {branch['id']}")
    run(con, "DROP TABLE lsn_demo")
    con.close()
    print("\nDone. The log is the database; pages are a cache; S3 remembers everything.")


if __name__ == "__main__":
    main()
