"""Sanitize raw Excel/CSV lead scrapes into verified data/leads.csv + audit report."""

import csv
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple
from urllib.parse import urlparse

import pandas as pd

BLOCKED_DOMAINS = {
    "cadillacfairview.com", "indigo.ca", "indigo.org.br", "goindigo.in", "indigocarhire.co.uk",
    "winners.ca", "tjxcanada.ca", "tjxeurope.com", "michaelkors.com", "michaelkors.ca", "michaelkors-ca.com",
    "canadiantire.ca", "loblaws.ca", "loblaw.ca", "michaels.com", "meetsoci.com", "purdys.com",
    "toronto.ca", "utoronto.ca", "ago.ca", "hhof.com", "apple.com", "ferragamo.com",
    "ediblearrangements.ca", "thestar.ca", "ised-isde.gc.ca", "berkeley.edu", "mctx.org",
    "transamerica.com", "dhairapyeducation.ro", "carnivalbkk.com", "bawi.admin-ch.admin-bva.inet.ch",
    "holtrenfrew.atlassian.net", "smilesofsanjose.com", "theclawus.com", "us.vector.com",
    "penumbrainc.com", "harbourfrontcentre.com", "thats-original.co.uk", "duncan.com",
    "teamrogersevents.com", "videotron.ca", "coloursuperior.co.uk", "metroservicecentrecanada.ca",
    "zcpro02.net", "studiomagazine.ca", "studiopazo.com", "japanobjects.com", "natvd.com",
}

BLOCKED_EMAIL_PREFIXES = (
    "privacy@", "legal@", "legalnotices@", "contracts@", "investorrelations@",
    "pr@", "mediarelations", "masterdata@", "jane_doe@", "jane.doe@", "janedoe@",
    "john_smith@", "john.smith@", "jane_d@", "janed@", "suppotr@", "annualpass@",
    "imagerequest@", "tickets@", "ouvidoria@", "massecurity@", "hsd@", "vendors@",
)

BLOCKED_BUSINESS_KEYWORDS = (
    "indigo", "winners", "michael kors", "canadian tire", "loblaws", "michaels",
    "purdys", "ferragamo", "apple ", "edible arrangements", "university of toronto",
    "shopago", "spirit of hockey", "st lawrence smoke",
)

PERSONAL_JUNK_EMAILS = {"ravihospital2011@gmail.com", "drrashmihomeopathy@gmail.com"}
EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")


def extract_city(address: str) -> str:
    if not isinstance(address, str):
        return "Toronto"
    m = re.search(r",\s*([A-Za-z\s]+?)\s+ON\b", address)
    return m.group(1).strip() if m else "Toronto"


def guess_first_name(email_addr: str) -> str:
    local = email_addr.split("@")[0].lower()
    generic = {
        "info", "hello", "hi", "contact", "support", "sales", "shop", "store",
        "customerservice", "service", "admin", "help", "orders", "eshop", "gallery",
        "ucanada", "gitanokit", "mikafleur", "mikafleurwebsite", "anfcanadagifts",
        "globalgiftscanada", "hanjibloorstore", "hanjiqueenstore", "hanjibeachstore",
        "happysoulonline", "happysoulinfo", "rosegardenflowers", "vendors",
    }
    if local in generic or any(
        g in local for g in ("store", "gift", "shop", "flower", "fleur", "info", "service", "online", "support", "canada")
    ):
        return ""
    if re.match(r"^[a-z]{3,14}$", local):
        return local.capitalize()
    return ""


def score_email(email_addr: str, website_domain: str) -> int:
    local, dom = email_addr.split("@")
    score = 0
    if website_domain and (dom == website_domain or dom.endswith("." + website_domain)):
        score += 50
    if guess_first_name(email_addr):
        score += 30
    elif local in ("hello", "hi", "contact", "info", "shop", "store"):
        score += 20
    elif local in ("sales", "support", "customerservice"):
        score += 10
    if dom in ("gmail.com", "yahoo.com", "live.ca"):
        score -= 5
    return score


def clean_dataframe(
    df: pd.DataFrame,
    calendar_link: str = "https://calendly.com/shahedul-islam-upskillconsultancy/30min",
) -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    cleaned: List[Dict[str, str]] = []
    rejected: List[Dict[str, str]] = []
    seen_emails = set()
    seen_store_keys = set()

    for _, row in df.iterrows():
        biz_name = str(row.get("Name", "") or "").strip()
        address = str(row.get("Address", "") or "").strip()
        website = str(row.get("Website", "") or "").strip()
        raw_emails = row.get("Emails", "")
        city = extract_city(address)

        if any(k in biz_name.lower() for k in BLOCKED_BUSINESS_KEYWORDS):
            rejected.append({"business": biz_name, "email": str(raw_emails), "reason": "Enterprise/Chain/Non-target"})
            continue
        if pd.isna(raw_emails) or not str(raw_emails).strip():
            rejected.append({"business": biz_name, "email": "", "reason": "No email present"})
            continue

        web_dom = ""
        if website and website != "nan":
            try:
                web_dom = urlparse(website).netloc.lower().replace("www.", "")
            except Exception:
                web_dom = ""

        candidates = []
        for token in re.split(r"[,;\s]+", str(raw_emails)):
            t = token.strip()
            if "：" in t:
                t = t.split("：")[-1].strip()
            if ":" in t:
                t = t.split(":")[-1].strip()
            t_low = t.lower()
            if not t_low:
                continue
            if not EMAIL_RE.match(t_low):
                rejected.append({"business": biz_name, "email": t, "reason": "Invalid syntax/URL/placeholder"})
                continue
            dom = t_low.split("@")[1]
            if dom in BLOCKED_DOMAINS or t_low in PERSONAL_JUNK_EMAILS:
                rejected.append({"business": biz_name, "email": t_low, "reason": f"Blocked domain ({dom})"})
                continue
            if any(t_low.startswith(p) for p in BLOCKED_EMAIL_PREFIXES):
                rejected.append({"business": biz_name, "email": t_low, "reason": "Blocked prefix/placeholder"})
                continue
            candidates.append(t_low)

        if not candidates:
            continue

        candidates = sorted(set(candidates), key=lambda e: (-score_email(e, web_dom), e))
        best = candidates[0]
        best_dom = best.split("@")[1]
        store_key = best_dom if best_dom not in ("gmail.com", "yahoo.com", "live.ca") else biz_name.lower()

        if best in seen_emails or store_key in seen_store_keys:
            rejected.append({"business": biz_name, "email": best, "reason": "Duplicate store/domain"})
            continue

        seen_emails.add(best)
        seen_store_keys.add(store_key)
        for sec in candidates[1:]:
            rejected.append({"business": biz_name, "email": sec, "reason": f"Secondary email (primary: {best})"})

        cleaned.append({
            "email": best,
            "first_name": guess_first_name(best),
            "company_name": biz_name,
            "city": city,
            "revenue_target": "lost online sales and stockouts",
            "calendar_link": calendar_link,
            "status": "pending",
        })
    return cleaned, rejected


def main() -> int:
    if len(sys.argv) < 3:
        print("Usage: python scripts/clean_leads.py <input.xlsx> <output_leads.csv> [audit_rejected.csv]")
        return 1
    in_path = Path(sys.argv[1])
    out_path = Path(sys.argv[2])
    audit_path = Path(sys.argv[3]) if len(sys.argv) > 3 else out_path.with_name("rejected_audit.csv")

    xls = pd.ExcelFile(in_path)
    df = pd.read_excel(in_path, sheet_name=xls.sheet_names[0])
    cleaned, rejected = clean_dataframe(df)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["email", "first_name", "company_name", "city", "revenue_target", "calendar_link", "status"],
        )
        writer.writeheader()
        writer.writerows(cleaned)

    with open(audit_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["business", "email", "reason"])
        writer.writeheader()
        writer.writerows(rejected)

    print(f"Cleaned leads: {len(cleaned)} -> {out_path} | Rejected logged: {len(rejected)} -> {audit_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
