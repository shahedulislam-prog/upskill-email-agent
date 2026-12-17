"""Main orchestration loop for InSight AI / UpSkill Consultancy BDR Agent."""

import logging
import os
import random
import time
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from agent import __version__
from agent.config import Config
from agent.mailer import MailerService
from agent.renderer import TemplateRenderer
from agent.store import StateStore

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


def run(config: Optional[Config] = None) -> int:
    config = config or Config.from_env()
    logger.info("=== EML / UPSKILL EMAIL AGENT v%s START ===", __version__)

    if not config.DRY_RUN and (not config.SMTP_USER or not config.SMTP_PASS):
        logger.error("Missing SMTP_USER or SMTP_PASS environment variables.")
        return 1
    if not os.path.exists(config.LEADS_CSV):
        logger.error("Leads file not found: %s", config.LEADS_CSV)
        return 1
    if not os.path.isdir(config.TEMPLATE_DIR):
        logger.error("Templates directory not found: %s", config.TEMPLATE_DIR)
        return 1
    if config.DRY_RUN:
        logger.warning(
            "DRY RUN MODE ACTIVE - No emails will be sent and DB state will NOT be mutated."
        )

    if config.DRY_RUN:
        store = StateStore(":memory:")
        if os.path.exists(config.STATE_DB):
            disk_store = StateStore(config.STATE_DB)
            disk_store.conn.backup(store.conn)
            disk_store.close()
    else:
        store = StateStore(config.STATE_DB)

    renderer = TemplateRenderer(config.TEMPLATE_DIR)
    mailer = MailerService(config)

    sent_count = 0
    replied_list: List[str] = []
    bounced_list: List[str] = []
    unsub_list: List[str] = []

    try:
        store.sync_leads_from_csv(config.LEADS_CSV, config.SUPPRESSION_CSV)

        if config.SMTP_USER and config.SMTP_PASS:
            active_emails = store.get_all_active_emails()
            logger.info(
                "Scanning inbox for replies/bounces across %d active contacts...",
                len(active_emails),
            )
            replied_list, async_bounces, unsub_list = mailer.check_inbox_events(
                active_emails
            )
            for addr in replied_list:
                store.mark_replied(addr)
                logger.info("Reply detected from %s - sequence stopped.", addr)
            for addr in unsub_list:
                store.mark_unsubscribed(addr)
                logger.info("Unsubscribe detected from %s - sequence stopped.", addr)
            for addr in async_bounces:
                store.mark_bounced(addr)
                bounced_list.append(addr)
                logger.warning("Async bounce detected for %s - sequence stopped.", addr)

        cutoff = (
            datetime.now(timezone.utc) - timedelta(days=config.DAYS_BETWEEN_EMAILS)
        ).strftime("%Y-%m-%d")
        leads_to_send = store.get_pending_leads(cutoff, config.MAX_SEQUENCE_STEPS)
        logger.info("Found %d leads eligible for outreach.", len(leads_to_send))

        for lead in leads_to_send:
            if sent_count >= config.DAILY_SEND_LIMIT:
                logger.info(
                    "Daily send limit (%d) reached. Stopping.", config.DAILY_SEND_LIMIT
                )
                break

            next_step = lead["sequence_step"] + 1
            template_name = f"email_{next_step}.html"
            if not os.path.exists(os.path.join(config.TEMPLATE_DIR, template_name)):
                logger.warning(
                    "Template %s not found; skipping %s", template_name, lead["email"]
                )
                continue

            company = lead["company_name"] or "your gift shop"
            variables = {
                "first_name": lead["first_name"] or "there",
                "company_name": company,
                "city": lead["city"] or "Toronto",
                "revenue_target": lead["revenue_target"] or "lost online sales and stockouts",
                "calendar_link": lead["calendar_link"] or config.DEFAULT_CALENDAR_LINK,
                "sender_name": config.SENDER_NAME,
                "sender_email": config.SMTP_USER or "shahedul.islam@upskillconsultancy.com",
                "company_address": config.COMPANY_ADDRESS,
            }

            try:
                html_body, plain_body = renderer.render(template_name, variables)
            except Exception as e:
                logger.error("Template render failed for %s: %s", lead["email"], e)
                continue

            subject_map = {
                1: f"Quick question regarding {company}",
                2: f"Re: Quick question regarding {company}",
                3: f"Closing the loop — {company}",
            }
            subject = subject_map.get(next_step, f"Following up regarding {company}")

            result = mailer.send_email(lead["email"], subject, html_body, plain_body)
            if result == "sent":
                store.mark_sent(lead["email"], next_step)
                sent_count += 1
                time.sleep(
                    random.uniform(config.MIN_DELAY_SECONDS, config.MAX_DELAY_SECONDS)
                )
            elif result == "dry_run":
                sent_count += 1
            elif result == "bounced":
                store.mark_bounced(lead["email"])
                bounced_list.append(lead["email"])

        stats = store.stats()
        logger.info(
            "Run complete. Sent/Previewed: %d | Bounced: %d | Replies: %d | Unsubscribes: %d",
            sent_count,
            len(bounced_list),
            len(replied_list),
            len(unsub_list),
        )
        logger.info("Database totals: %s", stats)
        return 0
    except Exception as e:
        logger.critical("Fatal error: %s", e, exc_info=True)
        return 1
    finally:
        mailer.close_smtp()
        store.close()
