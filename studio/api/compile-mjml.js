/**
 * Vercel Serverless Function: POST /api/compile-mjml
 * Security:
 *  - POST-only with same-origin guard (optional ALLOWED_ORIGIN override)
 *  - 200 KB input payload cap to protect Fluid Compute quota
 *  - ignoreIncludes: true & useMjmlConfigOptions: false (blocks SSRF/LFI)
 *  - Preserves Jinja2 {{ ... }} delimiters inside CSS/attributes
 */

const mjml2html = require("mjml");

const MAX_BYTES = 200 * 1024;
const GMAIL_CLIP_BYTES = 102 * 1024;

module.exports = async function handler(req, res) {
  res.setHeader("Cache-Control", "no-store");
  res.setHeader("X-Content-Type-Options", "nosniff");

  if (req.method === "OPTIONS") {
    return res.status(204).end();
  }
  if (req.method !== "POST") {
    return res.status(405).json({ error: "Method Not Allowed. Use POST." });
  }

  // Same-origin abuse guard
  const origin = req.headers.origin || "";
  const host = req.headers.host || "";
  const allowedOrigin = process.env.ALLOWED_ORIGIN || "";
  if (origin) {
    const isSameHost = origin.replace(/^https?:\/\//, "") === host;
    const isAllowed = allowedOrigin && origin === allowedOrigin;
    const isLocal = origin.startsWith("http://localhost:") || origin.startsWith("http://127.0.0.1:");
    if (!isSameHost && !isAllowed && !isLocal) {
      return res.status(403).json({ error: "Forbidden origin." });
    }
  }

  const startedAt = Date.now();
  try {
    const body = typeof req.body === "string" ? JSON.parse(req.body) : req.body || {};
    const source = typeof body.mjml === "string" ? body.mjml : "";

    if (!source.trim()) {
      return res.status(400).json({ error: "Missing 'mjml' string in request body." });
    }
    const inputBytes = Buffer.byteLength(source, "utf8");
    if (inputBytes > MAX_BYTES) {
      return res.status(413).json({ error: `MJML payload exceeds ${MAX_BYTES} bytes limit.` });
    }

    const result = mjml2html(source, {
      validationLevel: "soft",
      ignoreIncludes: true,
      useMjmlConfigOptions: false,
      keepComments: false,
      minify: false,
      sanitizeStyles: true,
      templateSyntax: [{ prefix: "{{", suffix: "}}" }]
    });

    const html = result.html || "";
    const byteSize = Buffer.byteLength(html, "utf8");

    return res.status(200).json({
      html,
      errors: (result.errors || []).map((e) => ({
        line: e.line,
        tagName: e.tagName,
        message: e.message
      })),
      byteSize,
      clippedByGmail: byteSize > GMAIL_CLIP_BYTES,
      compileMs: Date.now() - startedAt
    });
  } catch (err) {
    return res.status(422).json({
      error: "MJML compilation failed.",
      detail: err && err.message ? String(err.message).slice(0, 300) : "Invalid markup"
    });
  }
};
