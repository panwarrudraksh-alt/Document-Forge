"""Server-side access to the private Document Forge schema in Supabase Postgres."""

from contextlib import contextmanager
from pathlib import Path

import psycopg

from draft_files import decode_draft, encode_draft


SCHEMA = Path(__file__).with_name("accounts.sql").read_text(encoding="utf-8")


class AccountStore:
    def __init__(self, database_url):
        self.database_url = database_url

    @contextmanager
    def connection(self):
        with psycopg.connect(
            self.database_url, connect_timeout=5, prepare_threshold=None, sslmode="require",
        ) as conn:
            conn.execute("SET LOCAL statement_timeout = '8s'")
            yield conn

    def initialize(self):
        with self.connection() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(197355121)")
            if not conn.execute("SELECT to_regnamespace('docforge') IS NOT NULL").fetchone()[0]:
                conn.execute("CREATE SCHEMA docforge")
            conn.execute(SCHEMA)

    def visit(self, session_id, subject):
        with self.connection() as conn:
            conn.execute("DELETE FROM docforge.visits WHERE started_at < now() - interval '30 days'")
            conn.execute(
                """INSERT INTO docforge.visits (session_id, signed_in)
                   VALUES (%s, %s) ON CONFLICT DO NOTHING""",
                (session_id, subject is not None),
            )
            if subject:
                conn.execute(
                    """INSERT INTO docforge.accounts (subject) VALUES (%s)
                       ON CONFLICT (subject) DO UPDATE SET last_seen = now()""",
                    (subject,),
                )

    def save(self, subject, draft_id, title, fields):
        if not title.strip() or len(title) > 100:
            raise ValueError("Enter a draft name of up to 100 characters.")
        payload = encode_draft(fields)
        decode_draft(payload)
        with self.connection() as conn:
            # Serialize the quota check for simultaneous saves from multiple tabs.
            conn.execute("SELECT 1 FROM docforge.accounts WHERE subject = %s FOR UPDATE", (subject,))
            count, size = conn.execute(
                """SELECT count(*), coalesce(sum(octet_length(payload)), 0)
                   FROM docforge.drafts WHERE owner_id = %s""",
                (subject,),
            ).fetchone()
            if count >= 30 or size + len(payload) > 10 * 1024 * 1024:
                raise ValueError("Account storage is full. Download or remove old drafts before saving another copy.")
            conn.execute(
                """INSERT INTO docforge.drafts (owner_id, id, title, payload)
                   VALUES (%s, %s, %s, %s) ON CONFLICT (owner_id, id) DO NOTHING""",
                (subject, draft_id, title.strip(), payload),
            )

    def drafts(self, subject):
        with self.connection() as conn:
            return conn.execute(
                """SELECT id, title, saved_at FROM docforge.drafts
                   WHERE owner_id = %s ORDER BY saved_at DESC""",
                (subject,),
            ).fetchall()

    def load(self, subject, draft_id):
        with self.connection() as conn:
            row = conn.execute(
                "SELECT payload FROM docforge.drafts WHERE owner_id = %s AND id = %s",
                (subject, draft_id),
            ).fetchone()
        if row is None:
            raise ValueError("This draft is no longer available. Refresh the list and try again.")
        return decode_draft(bytes(row[0]))

    def delete(self, subject, draft_id):
        with self.connection() as conn:
            conn.execute(
                "DELETE FROM docforge.drafts WHERE owner_id = %s AND id = %s",
                (subject, draft_id),
            )

    def delete_account(self, subject):
        with self.connection() as conn:
            conn.execute("DELETE FROM docforge.accounts WHERE subject = %s", (subject,))

    def overview(self):
        with self.connection() as conn:
            totals = conn.execute(
                """SELECT count(*), count(*) FILTER (WHERE last_seen >=
                          (date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC') - interval '29 days')
                   FROM docforge.accounts"""
            ).fetchone()
            traffic = conn.execute(
                """SELECT (started_at AT TIME ZONE 'UTC')::date AS day, count(*),
                          count(*) FILTER (WHERE signed_in)
                   FROM docforge.visits
                   WHERE started_at >= (date_trunc('day', now() AT TIME ZONE 'UTC')
                         AT TIME ZONE 'UTC') - interval '29 days'
                   GROUP BY day ORDER BY day"""
            ).fetchall()
        return totals, traffic
