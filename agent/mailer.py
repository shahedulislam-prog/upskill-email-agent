"""Persistent SMTP sender and read-only IMAP reply/bounce/unsubscribe scanner."""

import email
import imaplib
import logging
import smtplib
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formatdate, make_msgid, parseaddr
from typing import List, Optional, Tuple

from agent.config import Config

logger = logging.getLogger(__name__)


class MailerService:
    def __init__(self, config: Config):
        self.config = config
        self._smtp: Optional[smtplib.SMTP] = None

    def _get_smtp(self) -> smtplib.SMTP:
        if self._smtp is not None:
            try:
                if self._smtp.noop()[0] == 250:
                    return self._smtp
            except Exception:
                self.close_smtp()

        server = smtplib.SMTP(self.config.SMTP_SERVER, self.config.SMTP_PORT, timeout=30)
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(self.config.SMTP_USER, self.config.SMTP_PASS)
        self._smtp = server
        return server

    def close_smtp(self) -> None:
        if self._smtp is not None:
            try:
                self._smtp.quit()
            except Exception:
                pass
            self._smtp = None

    def send_email(
        self, to_email: str, subject: str, html_body: str, plain_body: str
    ) -> str:
        """Send multipart/alternative email. Returns 'sent', 'dry_run', 'bounced', or 'error'."""
        if self.config.DRY_RUN:
            logger.info("[DRY RUN] Would send to %s | Subject: %s", to_email, subject)
            return "dry_run"

        msg = MIMEMultipart("alternative")
        msg["From"] = f"{self.config.SENDER_NAME} <{self.config.SMTP_USER}>"
        msg["To"] = to_email
        msg["Reply-To"] = self.config.REPLY_TO
        msg["Subject"] = subject
        msg["Date"] = formatdate(localtime=False)
        domain = (
            self.config.SMTP_USER.split("@")[-1]
            if "@" in self.config.SMTP_USER
            else "upskillconsultancy.com"
        )
        msg["Message-ID"] = make_msgid(domain=domain)
        msg["List-Unsubscribe"] = f"<mailto:{self.config.REPLY_TO}?subject=Unsubscribe>"

        msg.attach(MIMEText(plain_body, "plain", "utf-8"))
        msg.attach(MIMEText(html_body, "html", "utf-8"))

        try:
            server = self._get_smtp()
            server.sendmail(self.config.SMTP_USER, [to_email], msg.as_string())
            logger.info("Sent to %s", to_email)
            return "sent"
        except smtplib.SMTPRecipientsRefused:
            logger.warning("Synchronous bounce: %s", to_email)
            return "bounced"
        except Exception as e:
            logger.error("Failed to send to %s: %s", to_email, e)
            self.close_smtp()
            return "error"

    def check_inbox_events(
        self, active_emails: List[str]
    ) -> Tuple[List[str], List[str], List[str]]:
        """Scan inbox read-only for replies, unsubscribes, and async DSN bounces."""
        replied: List[str] = []
        bounced: List[str] = []
        unsubscribed: List[str] = []
        if not active_emails:
            return replied, bounced, unsubscribed

        active_set = {e.lower() for e in active_emails}
        try:
            mail = imaplib.IMAP4_SSL(self.config.IMAP_SERVER, self.config.IMAP_PORT)
            mail.login(self.config.SMTP_USER, self.config.SMTP_PASS)
            mail.select("INBOX", readonly=True)
            since_date = (
                datetime.now(timezone.utc)
                - timedelta(days=self.config.CHECK_REPLY_WINDOW_DAYS)
            ).strftime("%d-%b-%Y")
            status, messages = mail.search(None, f"(SINCE {since_date})")
            if status != "OK" or not messages[0]:
                mail.logout()
                return replied, bounced, unsubscribed

            for num in messages[0].split():
                try:
                    status, data = mail.fetch(
                        num, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT)])"
                    )
                    if status != "OK" or not data or not isinstance(data[0], tuple):
                        continue
                    msg = email.message_from_bytes(data[0][1])
                    from_addr = parseaddr(msg.get("From", ""))[1].lower()
                    subject = (msg.get("Subject") or "").lower()

                    if from_addr in active_set:
                        if "unsubscribe" in subject or "opt out" in subject:
                            unsubscribed.append(from_addr)
                        else:
                            replied.append(from_addr)
                        active_set.discard(from_addr)
                    elif (
                        any(k in from_addr for k in ("mailer-daemon", "postmaster"))
                        or "delivery status" in subject
                        or "undeliverable" in subject
                    ):
                        b_status, b_data = mail.fetch(num, "(BODY.PEEK[TEXT])")
                        if b_status == "OK" and b_data and isinstance(b_data[0], tuple):
                            body_text = b_data[0][1].decode("utf-8", errors="ignore").lower()
                            for candidate in list(active_set):
                                if candidate in body_text:
                                    bounced.append(candidate)
                                    active_set.discard(candidate)
                except Exception:
                    continue
            mail.logout()
        except Exception as e:
            logger.error("IMAP inbox check failed: %s", e)

        return replied, bounced, unsubscribed
