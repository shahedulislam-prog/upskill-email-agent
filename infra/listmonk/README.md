# $0 Broadcast Channel (`listmonk` + Neon + Render + Brevo SMTP)

Use this stack **only** for opt-in newsletters or one-off visual blasts—never overlap contacts actively running inside `upskill-email-agent`.

## Setup
1. **Neon Free Postgres (Permanent $0, 1 GB, 100 CU-hrs/mo):** Create a project in `us-east` (closest to Render/Toronto) and copy host/user/password.
2. **Render Free Web Service:** Import `infra/listmonk/render.yaml` and populate the `LISTMONK_db__*` and `LISTMONK_ADMIN_PASSWORD` secrets.
3. **Subdomain Isolation:** Authenticate `mail.upskillconsultancy.com` (SPF, DKIM, DMARC) in Brevo and connect Brevo Free SMTP (`smtp-relay.brevo.com`, port `587`, 300/day) inside listmonk Settings -> SMTP.
4. **Known Free-Tier Trade-offs:** Render free instances spin down after 15 minutes of inactivity (~30–50s wake-up on click/unsubscribe links). Keep scheduled cold drips in GitHub Actions (`email-agent.yml`).
