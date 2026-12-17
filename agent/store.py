"""SQLite state store with suppression-list sync and idempotent writes."""

import csv
import logging
import os
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Set, Tuple

logger = logging.getLogger(__name__)

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")


def is_valid_email(addr: str) -> bool:
    return bool(addr and EMAIL_REGEX.match(addr.strip()))


class StateStore:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.conn = sqlite3.connect(self.db_path, timeout=10.0)
        # Single-file journal mode ensures Git commits capture full state cleanly
        self.conn.execute("PRAGMA journal_mode=DELETE;")
        self.conn.execute("PRAGMA busy_timeout=5000;")
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS leads (
                email TEXT PRIMARY KEY,
                first_name TEXT,
                company_name TEXT,
                city TEXT,
                revenue_target TEXT,
                calendar_link TEXT,
                status TEXT DEFAULT 'pending',
                sequence_step INTEGER DEFAULT 0,
                last_sent_date TEXT,
                replied INTEGER DEFAULT 0,
                bounced INTEGER DEFAULT 0,
                unsubscribed INTEGER DEFAULT 0
            )
        """)
        existing_cols = {
            row[1] for row in self.conn.execute("PRAGMA table_info(leads)").fetchall()
        }
        if "unsubscribed" not in existing_cols:
            self.conn.execute(
                "ALTER TABLE leads ADD COLUMN unsubscribed INTEGER DEFAULT 0"
            )
        self.conn.commit()

    def load_suppression_set(self, suppression_csv: str) -> Tuple[Set[str], Set[str]]:
        """Load suppressed exact emails and suppressed domains from suppression.csv."""
        blocked_emails: Set[str] = set()
        blocked_domains: Set[str] = set()
        if not suppression_csv or not os.path.exists(suppression_csv):
            return blocked_emails, blocked_domains
        with open(suppression_csv, mode="r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                entry = (row.get("email_or_domain") or row.get("email") or "").strip().lower()
                if not entry:
                    continue
                if "@" in entry:
                    blocked_emails.add(entry)
                else:
                    blocked_domains.add(entry.lstrip("@"))
        return blocked_emails, blocked_domains

    def sync_leads_from_csv(
        self, csv_path: str, suppression_csv: str = ""
    ) -> Tuple[int, int]:
        blocked_emails, blocked_domains = self.load_suppression_set(suppression_csv)
        added = 0
        opted_out = 0

        # Apply suppression list to any existing DB leads first
        if blocked_emails or blocked_domains:
            cur = self.conn.execute("SELECT email FROM leads WHERE unsubscribed = 0")
            for (existing_email,) in cur.fetchall():
                low = existing_email.lower()
                dom = low.split("@")[-1] if "@" in low else ""
                if low in blocked_emails or dom in blocked_domains:
                    self.conn.execute(
                        "UPDATE leads SET unsubscribed = 1, status = 'unsubscribed' WHERE lower(email) = ?",
                        (low,),
                    )
                    opted_out += 1

        with open(csv_path, mode="r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                email_addr = (row.get("email") or "").strip().lower()
                if not is_valid_email(email_addr):
                    continue
                domain = email_addr.split("@")[1]
                csv_status = (row.get("status") or "pending").strip().lower()
                is_unsub = int(
                    csv_status in ("unsubscribed", "do_not_contact", "opt_out")
                    or email_addr in blocked_emails
                    or domain in blocked_domains
                )

                try:
                    cur = self.conn.execute(
                        "SELECT 1 FROM leads WHERE lower(email) = ?", (email_addr,)
                    )
                    if cur.fetchone() is None:
                        self.conn.execute(
                            """
                            INSERT INTO leads
                            (email, first_name, company_name, city, revenue_target, calendar_link, status, unsubscribed)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                email_addr,
                                (row.get("first_name") or "").strip(),
                                (row.get("company_name") or "").strip(),
                                (row.get("city") or "").strip(),
                                (row.get("revenue_target") or "").strip(),
                                (row.get("calendar_link") or "").strip(),
                                "unsubscribed" if is_unsub else "pending",
                                is_unsub,
                            ),
                        )
                        added += 1
                    elif is_unsub:
                        self.conn.execute(
                            "UPDATE leads SET unsubscribed = 1, status = 'unsubscribed' WHERE lower(email) = ?",
                            (email_addr,),
                        )
                        opted_out += 1
                except sqlite3.Error as e:
                    logger.warning("Skipping %s: %s", email_addr, e)

        self.conn.commit()
        logger.info(
            "Leads sync complete. New leads added: %d | Opt-outs applied: %d",
            added,
            opted_out,
        )
        return added, opted_out

    def get_pending_leads(self, cutoff_date: str, max_steps: int) -> List[Dict[str, Any]]:
        cursor = self.conn.execute(
            """
            SELECT * FROM leads
            WHERE replied = 0 AND bounced = 0 AND unsubscribed = 0
              AND sequence_step < ?
              AND (last_sent_date IS NULL OR last_sent_date <= ?)
            ORDER BY sequence_step ASC, email ASC
            """,
            (max_steps, cutoff_date),
        )
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def get_all_active_emails(self) -> List[str]:
        cursor = self.conn.execute(
            "SELECT email FROM leads WHERE replied = 0 AND bounced = 0 AND unsubscribed = 0"
        )
        return [row[0].lower() for row in cursor.fetchall()]

    def mark_sent(self, email_addr: str, step: int) -> None:
        today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        self.conn.execute(
            "UPDATE leads SET sequence_step = ?, last_sent_date = ?, status = 'sent' WHERE lower(email) = ?",
            (step, today_utc, email_addr.lower()),
        )
        self.conn.commit()

    def mark_replied(self, email_addr: str) -> None:
        self.conn.execute(
            "UPDATE leads SET replied = 1, status = 'replied' WHERE lower(email) = ?",
            (email_addr.lower(),),
        )
        self.conn.commit()

    def mark_bounced(self, email_addr: str) -> None:
        self.conn.execute(
            "UPDATE leads SET bounced = 1, status = 'bounced' WHERE lower(email) = ?",
            (email_addr.lower(),),
        )
        self.conn.commit()

    def mark_unsubscribed(self, email_addr: str) -> None:
        self.conn.execute(
            "UPDATE leads SET unsubscribed = 1, status = 'unsubscribed' WHERE lower(email) = ?",
            (email_addr.lower(),),
        )
        self.conn.commit()

    def stats(self) -> Dict[str, int]:
        s: Dict[str, int] = {}
        cur = self.conn.execute(
            "SELECT COUNT(*) FROM leads WHERE replied = 0 AND bounced = 0 AND unsubscribed = 0"
        )
        s["active"] = cur.fetchone()[0]
        for status in ("replied", "bounced", "unsubscribed"):
            cur = self.conn.execute(
                "SELECT COUNT(*) FROM leads WHERE status = ?", (status,)
            )
            s[status] = cur.fetchone()[0]
        return s

    def close(self) -> None:
        try:
            self.conn.close()
        except Exception:
            pass
