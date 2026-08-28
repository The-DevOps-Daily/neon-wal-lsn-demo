# neon-wal-lsn-demo

Watch the WAL become the database. This script runs the hands-on session from the companion DevOps Daily post: it writes 1,000 rows while recording the LSN, deletes them all, then creates a branch pointed at the pre-delete LSN and shows every row intact, in under a second, with nothing copied.

The point being demonstrated: on Lakebase Postgres the write-ahead log is the source of truth, pages are derived from it, and any LSN within your retention window is an addressable state of the whole database. Branching and point-in-time restore are pointers, not copies, so they cost the same at 10 MB and 10 TB.

## What it does

1. Creates `lsn_demo` and inserts 1,000 rows, recording `pg_current_wal_insert_lsn()` before and after
2. Deletes everything (the mistake)
3. Creates a branch at the pre-delete LSN through the Neon API, timed
4. Connects to the branch and verifies all 1,000 rows are back
5. Cleans up the branch and the table

## Run it

You need a project on Neon (the free plan works).

```bash
pip install pg8000
cp .env.example .env   # fill in your values
set -a; source .env; set +a
python3 demo.py
```

Example output from a real run:

```text
--- 3. branch back to 0/28EE470 ---
branch br-polished-lake-axkyow40 at parent_lsn 0/28EE470 created in 0.46s

--- 4. verify on the branch ---
first connection (cold compute): 1.15s
>> SELECT count(*) FROM lsn_demo
   1000
```

## Environment

| Variable | What it is |
| --- | --- |
| `DATABASE_URL` | Connection string for the branch to run the demo on |
| `NEON_API_KEY` | API key from the Neon console (Account settings, API keys) |
| `NEON_PROJECT` | The project id, e.g. `curly-tree-13398504` |

The demo writes only to its own `lsn_demo` table and deletes the branch it creates, but run it against a scratch project, not production.

## License

MIT
