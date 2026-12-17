"""Jinja2 template renderer with plain-text fallback and Gmail clip check."""

import html
import logging
import re
from typing import Dict, Tuple

from jinja2 import Environment, FileSystemLoader

logger = logging.getLogger(__name__)

GMAIL_CLIP_LIMIT_BYTES = 102 * 1024  # 102 KB


def html_to_plain_text(html_body: str) -> str:
    """Convert rendered HTML email into a clean plain-text multipart fallback."""
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", "", html_body)
    text = re.sub(r"(?is)<!--.*?-->", "", text)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"(?i)</(p|div|h1|h2|h3|li|tr)>", "\n", text)
    text = re.sub(r"(?i)<li[^>]*>", "• ", text)
    text = re.sub(
        r'(?is)<a[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
        r"\2 (\1)",
        text,
    )
    text = re.sub(r"<[^>]+>", "", text)
    text = html.unescape(text)
    lines = [line.strip() for line in text.splitlines()]
    cleaned = "\n".join(lines)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


class TemplateRenderer:
    def __init__(self, template_dir: str):
        self.env = Environment(
            loader=FileSystemLoader(template_dir), autoescape=True
        )

    def render(self, template_name: str, variables: Dict[str, str]) -> Tuple[str, str]:
        template = self.env.get_template(template_name)
        rendered_html = template.render(**variables)
        byte_len = len(rendered_html.encode("utf-8"))
        if byte_len > GMAIL_CLIP_LIMIT_BYTES:
            logger.warning(
                "Template %s is %d bytes (>102 KB Gmail clip threshold).",
                template_name,
                byte_len,
            )
        plain_text = html_to_plain_text(rendered_html)
        return rendered_html, plain_text
