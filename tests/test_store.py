import csv
import os
import tempfile
import unittest
from pathlib import Path

from agent.config import Config
from agent.runner import run
from agent.store import StateStore


class TestStateStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db_path = str(self.root / "test_state.db")
        self.leads_csv = str(self.root / "leads.csv")
        self.suppression_csv = str(self.root / "suppression.csv")

        with open(self.leads_csv, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["email", "first_name", "company_name", "city", "revenue_target", "calendar_link", "status"])
            w.writerow(["Kristen@CocktailEmporium.com", "Kristen", "Cocktail Emporium", "Toronto", "lost sales", "https://cal.test", "pending"])
            w.writerow(["blocked@example.com", "Bob", "Blocked Shop", "Toronto", "lost sales", "https://cal.test", "pending"])
            w.writerow(["optout@shop.ca", "Sue", "OptOut Shop", "Toronto", "lost sales", "https://cal.test", "unsubscribed"])
            w.writerow(["not-an-email", "Bad", "Junk", "Toronto", "", "", "pending"])

        with open(self.suppression_csv, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["email_or_domain", "reason"])
            w.writerow(["example.com", "Test domain block"])

    def tearDown(self):
        self.tmp.cleanup()

    def test_sync_lowercases_and_enforces_suppression(self):
        store = StateStore(self.db_path)
        added, _ = store.sync_leads_from_csv(self.leads_csv, self.suppression_csv)
        self.assertEqual(added, 3)  # invalid syntax skipped
        pending = store.get_pending_leads("2099-01-01", 3)
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["email"], "kristen@cocktailemporium.com")
        store.close()

    def test_case_insensitive_reply_stops_sequence(self):
        store = StateStore(self.db_path)
        store.sync_leads_from_csv(self.leads_csv, self.suppression_csv)
        store.mark_replied("KRISTEN@COCKTAILEMPORIUM.COM")
        self.assertEqual(store.get_pending_leads("2099-01-01", 3), [])
        self.assertEqual(store.stats()["replied"], 1)
        store.close()

    def test_dry_run_does_not_mutate_disk_db(self):
        # Create fresh DB first with 0 sent
        store = StateStore(self.db_path)
        store.sync_leads_from_csv(self.leads_csv, self.suppression_csv)
        store.close()

        cfg = Config(
            SMTP_USER="",
            SMTP_PASS="",
            LEADS_CSV=self.leads_csv,
            SUPPRESSION_CSV=self.suppression_csv,
            STATE_DB=self.db_path,
            TEMPLATE_DIR="templates/dist",
            DRY_RUN=True,
        )
        exit_code = run(cfg)
        self.assertEqual(exit_code, 0)

        # Verify on-disk DB still shows sequence_step == 0
        verify = StateStore(self.db_path)
        pending = verify.get_pending_leads("2099-01-01", 3)
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["sequence_step"], 0)
        verify.close()


if __name__ == "__main__":
    unittest.main()
