#!/usr/bin/env bash
set -euo pipefail

REPO_URL="${1:-https://github.com/shahedulislam-prog/upskill-email-agent.git}"
WORK_DIR="$(mktemp -d)"
SRC_DIR="$(cd "$(dirname "$0")" && pwd)"

git clone "$REPO_URL" "$WORK_DIR"
cd "$WORK_DIR"

# Remove legacy broken nested paths cleanly
git rm -rf templates/templates 2>/dev/null || rm -rf templates/templates
git rm -f leads.csv 2>/dev/null || true

# Sync v3.0 monorepo files (excluding git metadata and helper scripts if desired)
rsync -av --exclude='.git' --exclude='email_state.db' "$SRC_DIR/" "$WORK_DIR/"

git add -A
git status --short
git commit -m "feat(v3.0): modular email agent, EML Vercel studio, MJML pipeline, and lead hygiene"
git push origin main
echo "Successfully pushed v3.0 monorepo to $REPO_URL"
