"""Optional integration test. Only a disposable local PostgreSQL instance is used."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import psycopg

from account_store import AccountStore

try:
    import pgserver
except ImportError:
    pgserver = None


@unittest.skipUnless(pgserver, "Install pgserver for local PostgreSQL integration tests")
class StorageTests(unittest.TestCase):
    def test_isolation_deletion_and_counts(self):
        with tempfile.TemporaryDirectory() as data:
            server = pgserver.get_server(Path(data), cleanup_mode="stop")
            try:
                connect = psycopg.connect
                with connect(server.get_uri()) as admin:
                    admin.execute("CREATE ROLE docforge_app LOGIN")
                    admin.execute("CREATE SCHEMA docforge AUTHORIZATION docforge_app")

                # The ephemeral test server does not have a TLS certificate.
                def local_connect(url, **options):
                    self.assertEqual(options.pop("sslmode"), "require")
                    return connect(url, user="docforge_app", sslmode="disable", **options)

                with patch("account_store.psycopg.connect", side_effect=local_connect):
                    store = AccountStore(server.get_uri())
                    store.initialize()
                    store.initialize()
                    with store.connection() as conn:
                        conn.execute(
                            "INSERT INTO docforge.visits VALUES (%s, false, now() - interval '31 days')",
                            (uuid4(),),
                        )
                    guest = uuid4()
                    store.visit(guest, None)
                    with store.connection() as conn:
                        self.assertEqual(conn.execute("SELECT count(*) FROM docforge.visits").fetchone(), (1,))
                    store.visit(guest, None)
                    store.visit(uuid4(), "alice")
                    store.visit(uuid4(), "alice")
                    store.visit(uuid4(), "bob")
                    draft = uuid4()
                    fields = {"f_name": "Alice", "skills": ["SQL"]}
                    store.save("alice", draft, "Private", fields)
                    self.assertEqual(store.drafts("bob"), [])
                    with self.assertRaises(ValueError):
                        store.load("bob", draft)
                    store.delete("bob", draft)
                    self.assertEqual(store.load("alice", draft), fields)
                    store.save("bob", draft, "Separate", {"f_name": "Bob"})
                    totals, traffic = store.overview()
                    self.assertEqual(totals, (2, 2))
                    self.assertEqual(sum(day[1] for day in traffic), 4)
                    self.assertEqual(sum(day[2] for day in traffic), 3)
                    store.delete_account("alice")
                    self.assertEqual(store.drafts("alice"), [])
                    self.assertEqual(store.load("bob", draft), {"f_name": "Bob"})
                    store.delete("bob", draft)
                    self.assertEqual(store.drafts("bob"), [])
                    self.assertEqual(store.overview()[0], (1, 1))
                    with store.connection() as conn:
                        conn.execute(
                            """INSERT INTO docforge.drafts (owner_id, id, title, payload)
                               SELECT 'bob', gen_random_uuid(), 'test', 'test' FROM generate_series(1, 30)"""
                        )
                    with self.assertRaisesRegex(ValueError, "storage is full"):
                        store.save("bob", uuid4(), "Overflow", fields)
            finally:
                server.cleanup()
