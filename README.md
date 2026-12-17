# upskill-email-agent (v3.0) + EML Studio

Zero-cost ($0/mo) B2B outbound drip engine and visual/MJML/Canva email studio for InSight AI / UpSkill Consultancy.

## Architecture
- `agent/` + `email_agent.py`: Reply-aware 3-step SMTP/IMAP sequence runner (GitHub Actions).
- `studio/`: **EML v3.0** visual + MJML + Canva HTML studio with `/api/compile-mjml` serverless endpoint (Vercel Hobby, Root Directory = `studio`).
- `templates/src/` & `templates/dist/`: MJML/HTML sources and Outlook/Gmail-safe compiled Jinja2 HTML.
- `scripts/`: `clean_leads.py` (scrape hygiene) and `lint_templates.py` (Jinja2 + CASL + 102 KB Gmail clip guard).
- `infra/`: Optional $0 `listmonk` (Render + Neon + Brevo SMTP) and `Plunk` Apps Script bridge.

## Vercel Deployment (EML Studio)
1. Push this repo to GitHub (`./push_to_github.sh` or `.\push_to_github.ps1`).
2. In Vercel: **Add New Project** -> Import `shahedulislam-prog/upskill-email-agent`.
3. Set **Root Directory** to `studio`.
4. Leave Build Command & Output Directory empty (Vercel auto-serves `index.html` + `api/compile-mjml.js` on Node 22.x).
5. Deploy.

## GitHub Actions Setup
- **Secrets:** `SMTP_USER` (`shahedul.islam@upskillconsultancy.com`), `SMTP_PASS` (Google Workspace App Password).
- **Variables:** `DRY_RUN=true` (verify first, then set `false`), `DAILY_SEND_LIMIT=45`.
