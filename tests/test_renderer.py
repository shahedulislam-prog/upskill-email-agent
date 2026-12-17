import unittest
from pathlib import Path

from agent.renderer import TemplateRenderer, html_to_plain_text
from scripts.lint_templates import lint_directory


class TestRendererAndLint(unittest.TestCase):
    def test_plain_text_conversion_preserves_links(self):
        raw = '<h1>Hello</h1><p>Book <a href="https://cal.example/30">here</a>.</p>'
        txt = html_to_plain_text(raw)
        self.assertIn("Hello", txt)
        self.assertIn("here (https://cal.example/30)", txt)

    def test_dist_templates_pass_lint(self):
        errors = lint_directory(Path("templates/dist"))
        self.assertEqual(errors, [])

    def test_render_outputs_html_and_plain(self):
        renderer = TemplateRenderer("templates/dist")
        html_out, plain_out = renderer.render(
            "email_1.html",
            {
                "first_name": "Kristen",
                "company_name": "Cocktail Emporium",
                "city": "Toronto",
                "revenue_target": "lost sales",
                "calendar_link": "https://cal.example",
                "sender_name": "Shahedul",
                "sender_email": "shahedul@upskillconsultancy.com",
                "company_address": "Suite-LL11, 82-11 37th Avenue, Jackson Heights, NY 11372",
            },
        )
        self.assertIn("Cocktail Emporium", html_out)
        self.assertIn("Unsubscribe", plain_out)


if __name__ == "__main__":
    unittest.main()
