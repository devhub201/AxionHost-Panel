import os, sqlite3, tempfile, unittest, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import core

class TxTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.db = core.connect(os.path.join(self.d, "t.db"))
        self.db.execute("CREATE TABLE t(x INTEGER)")

    def test_rollback_normal(self):
        with self.assertRaises(ValueError):
            with core.tx(self.db):
                self.db.execute("INSERT INTO t VALUES(1)"); raise ValueError("boom")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM t").fetchone()[0], 0)

    def test_real_error_survives_when_sqlite_already_rolled_back(self):
        # SQLite can end the transaction on its own (I/O error, disk full). The caller must still see the ORIGINAL error.
        with self.assertRaises(ValueError) as cm:
            with core.tx(self.db):
                self.db.execute("INSERT INTO t VALUES(1)")
                self.db.execute("ROLLBACK")
                raise ValueError("real cause")
        self.assertEqual(str(cm.exception), "real cause")

    def test_commit(self):
        with core.tx(self.db): self.db.execute("INSERT INTO t VALUES(7)")
        self.assertEqual(self.db.execute("SELECT x FROM t").fetchone()[0], 7)

if __name__ == "__main__": unittest.main()
