"""CI template linter: Jinja2 syntax, CASL compliance, broken links, and Gmail 102 KB guard."""

import re
import sys
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

GMAIL_CLIP_LIMIT_BYTES = 102 * 1024
REQUIRED_TEMPLATES = ("email_1.html", "email_2.html", "email_3.html")

SAMPLE_CONTEXT = {
    "first_name": "Kristen",
    "company_name": "Cocktail Emporium",
    "city": "Toronto",
    "revenue_target": "lost online sales and stockouts",
    "calendar_link": "https://calendly.com/shahedul-islam-upskillconsultancy/30min",
    "sender_name": "Shahedul Islam | InSight AI Consultancy",
    "sender_email": "shahedul.islam@upskillconsultancy.com",
    "company_address": "UpSkill Consultancy Inc., Suite-LL11, 82-11 37th Avenue, Jackson Heights, NY 11372",
}


def lint_directory(template_dir: Path) -> list:
    errors = []
    if not template_dir.is_dir():
        return [f"Missing template directory: {template_dir}"]

    env = Environment(
        loader=FileSystemLoader(str(template_dir)),
        autoescape=True,
        undefined=StrictUndefined,
    )

    for name in REQUIRED_TEMPLATES:
        path = template_dir / name
        if not path.exists():
            errors.append(f"Missing required template: {path}")
            continue

        raw = path.read_text(encoding="utf-8")
        try:
            rendered = env.get_template(name).render(**SAMPLE_CONTEXT)
        except Exception as e:
            errors.append(f"{name}: Jinja2 render error -> {e}")
            continue

        size_bytes = len(rendered.encode("utf-8"))
        if size_bytes > GMAIL_CLIP_LIMIT_BYTES:
            errors.append(f"{name}: {size_bytes} bytes exceeds 102 KB Gmail clip threshold")

        if not re.search(r"unsubscribe|opt[-\s]?out", rendered, re.IGNORECASE):
            errors.append(f"{name}: Missing CASL opt-out / unsubscribe wording")

        if "Jackson Heights" not in rendered and "{{ company_address }}" not in raw:
            errors.append(f"{name}: Missing CASL physical mailing address")

        if re.search(r'href=["\']#["\']', rendered, re.IGNORECASE):
            errors.append(f"{name}: Contains placeholder href='#' link")

        for img_tag in re.findall(r"<img\b[^>]*>", rendered, re.IGNORECASE):
            if not re.search(r'\balt=["\'][^"\']+["\']', img_tag, re.IGNORECASE):
                errors.append(f"{name}: Image tag missing non-empty alt attribute")

    return errors


def main() -> int:
    tdir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("templates/dist")
    errs = lint_directory(tdir)
    if errs:
        for e in errs:
            print(f"[LINT FAIL] {e}")
        return 1
    print(f"[LINT PASS] All {len(REQUIRED_TEMPLATES)} templates in {tdir} passed Jinja2, CASL, and Gmail clip checks.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
