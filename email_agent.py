"""
Upskill Consultancy BDR Email Agent (v2.0 - Production Build)
Author: Shahedul Islam
"""

import os
import re
import csv
import time
import smtplib
import imaplib
import email
import sqlite3
import logging
from datetime import datetime, timedelta
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Optional, List, Dict, Any

from jinja2 import Environment, FileSystemLoader

BUILD_TAG = "v2.0-email-agent"

def _env_int(name: str, default: int) -> int:
    try:
        return int(str(os.getenv(name, "")).strip() or default)
    except (TypeError, ValueError):
        return default

def _env_bool(name: str, default: bool = False) -> bool:
    return str(os.getenv(name, "")).strip().lower() in ("true", "1", "yes") if os.getenv(name) is not None else default

class Config:
    SMTP_SERVER: str = os.getenv("SMTP_SERVER", "smtp.gmail.com").strip()
    SMTP_PORT: int = _env_int("SMTP_PORT", 587)
    SMTP_USER: str = os.getenv("SMTP_USER", "").strip()
    SMTP_PASS: str = os.getenv("SMTP_PASS", "").strip()
    IMAP_SERVER: str = os.getenv("IMAP_SERVER", "imap.gmail.com").strip()
    IMAP_PORT: int = _env_int("IMAP_PORT", 993)
    SENDER_NAME: str = os.getenv("SENDER_NAME", "Shahedul Islam from Upskill")
    LEADS_CSV: str = "leads.csv"
    STATE_DB: str = "email_state.db"
    TEMPLATE_DIR: str = "templates"
    DAYS_BETWEEN_EMAILS: int = _env_int("DAYS_BETWEEN_EMAILS", 3)
    MAX_SEQUENCE_STEPS: int = _env_int("MAX_SEQUENCE_STEPS", 3)
    DAILY_SEND_LIMIT: int = _env_int("DAILY_SEND_LIMIT", 90)
    DRY_RUN: bool = _env_bool("DRY_RUN", False)
    CHECK_REPLY_WINDOW_DAYS: int = _env_int("CHECK_REPLY_WINDOW_DAYS", 14)

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-8s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
logger = logging.getLogger(__name__)

class StateStore:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.conn = sqlite3.connect(self.db_path, timeout=10.0)
        try:
            self.conn.execute("PRAGMA journal_mode=WAL;")
        except sqlite3.DatabaseError:
            pass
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
                bounced INTEGER DEFAULT 0
            )
        """)
        self.conn.commit()

    def sync_leads_from_csv(self, csv_path: str):
        added = 0
        with open(csv_path, mode='r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for row in reader:
                email_addr = (row.get('email') or '').strip()
                if not email_addr or '@' not in email_addr:
                    continue
                try:
                    cur = self.conn.execute("SELECT 1 FROM leads WHERE email = ?", (email_addr,))
                    if cur.fetchone() is None:
                        added += 1
                    self.conn.execute("""
                        INSERT OR IGNORE INTO leads 
                        (email, first_name, company_name, city, revenue_target, calendar_link) 
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (email_addr, row.get('first_name', '').strip(), row.get('company_name', '').strip(),
                          row.get('city', '').strip(), row.get('revenue_target', '').strip(), row.get('calendar_link', '').strip()))
                except sqlite3.Error as e:
                    logger.warning(f"Skipping {email_addr}: {e}")
        self.conn.commit()
        logger.info(f"Leads sync complete. New leads added this run: {added}")

    def get_pending_leads(self, cutoff_date: str, max_steps: int) -> List[Dict[str, Any]]:
        cursor = self.conn.execute("""
            SELECT * FROM leads 
            WHERE replied = 0 AND bounced = 0 AND sequence_step < ?
            AND (last_sent_date IS NULL OR last_sent_date <= ?)
        """, (max_steps, cutoff_date))
        columns = [col[0] for col in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]

    def get_all_pending_emails(self) -> List[str]:
        cursor = self.conn.execute("SELECT email FROM leads WHERE replied = 0 AND bounced = 0")
        return [row[0].lower() for row in cursor.fetchall()]

    def mark_sent(self, email_addr: str, step: int):
        self.conn.execute("UPDATE leads SET sequence_step = ?, last_sent_date = ?, status = 'sent' WHERE email = ?",
                          (step, datetime.now().strftime('%Y-%m-%d'), email_addr))
        self.conn.commit()
        try: self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        except Exception: pass

    def mark_replied(self, email_addr: str):
        self.conn.execute("UPDATE leads SET replied = 1, status = 'replied' WHERE email = ?", (email_addr,))
        self.conn.commit()

    def mark_bounced(self, email_addr: str):
        self.conn.execute("UPDATE leads SET bounced = 1, status = 'bounced' WHERE email = ?", (email_addr,))
        self.conn.commit()

    def stats(self) -> Dict[str, int]:
        s = {}
        cur = self.conn.execute("SELECT COUNT(*) FROM leads WHERE replied = 0 AND bounced = 0")
        s['active'] = cur.fetchone()[0]
        for status in ('replied', 'bounced'):
            cur = self.conn.execute("SELECT COUNT(*) FROM leads WHERE status = ?", (status,))
            s[status] = cur.fetchone()[0]
        return s

    def close(self):
        try:
            self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            self.conn.close()
        except Exception:
            pass

class EmailService:
    def __init__(self, config: Config):
        self.config = config
        self.env = Environment(loader=FileSystemLoader(config.TEMPLATE_DIR), autoescape=True)

    def render_template(self, template_name: str, variables: Dict[str, str]) -> str:
        template = self.env.get_template(template_name)
        return template.render(**variables)

    def send_email(self, to_email: str, subject: str, html_body: str):
        if self.config.DRY_RUN:
            logger.info(f"[DRY RUN] Would send to {to_email}: {subject}")
            return True
        msg = MIMEMultipart('alternative')
        msg['From'] = f"{self.config.SENDER_NAME} <{self.config.SMTP_USER}>"
        msg['To'] = to_email
        msg['Subject'] = subject
        msg.attach(MIMEText(html_body, 'html'))
        try:
            server = smtplib.SMTP(self.config.SMTP_SERVER, self.config.SMTP_PORT, timeout=30)
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(self.config.SMTP_USER, self.config.SMTP_PASS)
            server.sendmail(self.config.SMTP_USER, to_email, msg.as_string())
            server.quit()
            logger.info(f"Sent to {to_email}")
            return True
        except smtplib.SMTPRecipientsRefused:
            logger.warning(f"Bounced: {to_email}")
            return "bounced"
        except Exception as e:
            logger.error(f"Failed to send to {to_email}: {e}")
            return False

    def check_replies(self, pending_emails: List[str]) -> List[str]:
        replied = []
        if not pending_emails:
            return replied
        pending_set = set(e.lower() for e in pending_emails)
        try:
            mail = imaplib.IMAP4_SSL(self.config.IMAP_SERVER, self.config.IMAP_PORT)
            mail.login(self.config.SMTP_USER, self.config.SMTP_PASS)
            mail.select('inbox')
            since_date = (datetime.now() - timedelta(days=self.config.CHECK_REPLY_WINDOW_DAYS)).strftime("%d-%b-%Y")
            status, messages = mail.search(None, f'(SINCE {since_date})')
            if status != 'OK':
                mail.logout()
                return replied
            for num in messages[0].split():
                try:
                    status, data = mail.fetch(num, '(RFC822)')
                    if status != 'OK': continue
                    msg = email.message_from_bytes(data[0][1])
                    from_addr = email.utils.parseaddr(msg.get('From', ''))[1].lower()
                    if from_addr in pending_set:
                        replied.append(from_addr)
                        pending_set.discard(from_addr)
                except Exception:
                    continue
            mail.logout()
        except Exception as e:
            logger.error(f"IMAP error: {e}")
        return replied

def main():
    logger.info(f"=== BUILD {BUILD_TAG} START ===")
    config = Config()
    if not config.SMTP_USER or not config.SMTP_PASS:
        logger.error("Missing SMTP_USER or SMTP_PASS environment variables")
        return
    if not os.path.exists(config.LEADS_CSV):
        logger.error(f"Leads file not found: {config.LEADS_CSV}")
        return
    if not os.path.isdir(config.TEMPLATE_DIR):
        logger.error(f"Templates folder not found: {config.TEMPLATE_DIR}")
        return
    if config.DRY_RUN:
        logger.warning("DRY RUN MODE - no emails will be sent.")

    state_store = StateStore(config.STATE_DB)
    email_service = EmailService(config)
    replied_list = []
    sent_count = 0
    bounced_emails = []

    try:
        state_store.sync_leads_from_csv(config.LEADS_CSV)

        pending_emails = state_store.get_all_pending_emails()
        logger.info(f"Checking inbox for replies from {len(pending_emails)} pending contacts...")
        replied_list = email_service.check_replies(pending_emails)
        for addr in replied_list:
            state_store.mark_replied(addr)
            logger.info(f"Reply detected from {addr} - sequence stopped.")

        cutoff = (datetime.now() - timedelta(days=config.DAYS_BETWEEN_EMAILS)).strftime('%Y-%m-%d')
        leads_to_send = state_store.get_pending_leads(cutoff, config.MAX_SEQUENCE_STEPS)
        logger.info(f"Found {len(leads_to_send)} leads ready for outreach.")

        for lead in leads_to_send:
            if sent_count >= config.DAILY_SEND_LIMIT:
                logger.info("Daily send limit reached. Stopping.")
                break
            next_step = lead['sequence_step'] + 1
            template_name = f"email_{next_step}.html"
            if not os.path.exists(os.path.join(config.TEMPLATE_DIR, template_name)):
                logger.warning(f"Template {template_name} not found; skipping {lead['email']}")
                continue
            variables = {
                "first_name": lead['first_name'] or "there",
                "company_name": lead['company_name'] or "your company",
                "city": lead['city'] or "your area",
                "revenue_target": lead['revenue_target'] or "new revenue",
                "calendar_link": lead['calendar_link'] or "#",
                "sender_name": config.SENDER_NAME,
                "sender_email": config.SMTP_USER,
            }
            try:
                html_body = email_service.render_template(template_name, variables)
            except Exception as e:
                logger.error(f"Template render failed for {lead['email']}: {e}")
                continue
            subject_map = {
                1: f"Quick idea for {lead['company_name'] or 'your team'}",
                2: f"Following up - {lead['company_name'] or 'your team'}",
                3: f"Last note from {config.SENDER_NAME}",
            }
            subject = subject_map.get(next_step, f"Following up with {lead['company_name']}")
            result = email_service.send_email(lead['email'], subject, html_body)
            if result is True:
                state_store.mark_sent(lead['email'], next_step)
                sent_count += 1
                time.sleep(3)
            elif result == "bounced":
                state_store.mark_bounced(lead['email'])
                bounced_emails.append(lead['email'])

        stats = state_store.stats()
        logger.info(f"Run complete. Sent: {sent_count} | Bounced: {len(bounced_emails)} | Replies: {len(replied_list)}")
        logger.info(f"Database totals: {stats}")
    except Exception as e:
        logger.critical(f"Fatal error: {e}")
    finally:
        state_store.close()

if __name__ == "__main__":
    main()
