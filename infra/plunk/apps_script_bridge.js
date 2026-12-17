/**
 * Optional Lid v3.1 (Google Apps Script) -> Plunk Free Cloud (1,000 emails/mo) Event Bridge.
 * Store PLUNK_SECRET_KEY in Apps Script Project Properties (never hardcode in source).
 */
function triggerPlunkLeadEvent(lead) {
  const apiKey = PropertiesService.getScriptProperties().getProperty("PLUNK_SECRET_KEY");
  if (!apiKey) throw new Error("Missing PLUNK_SECRET_KEY in Script Properties.");

  const payload = {
    event: "retail_lead_captured",
    email: String(lead.email || "").trim().toLowerCase(),
    subscribed: true,
    data: {
      first_name: lead.first_name || "there",
      company_name: lead.company_name || "your gift shop",
      city: lead.city || "Toronto"
    }
  };

  const resp = UrlFetchApp.fetch("https://api.useplunk.com/v1/track", {
    method: "post",
    contentType: "application/json",
    headers: { Authorization: "Bearer " + apiKey },
    payload: JSON.stringify(payload),
    muteHttpExceptions: true
  });

  if (resp.getResponseCode() >= 400) {
    throw new Error("Plunk API error " + resp.getResponseCode() + ": " + resp.getContentText());
  }
  return JSON.parse(resp.getContentText());
}
