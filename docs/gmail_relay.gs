/**
 * Gmail relay for Therapy Notes (free, no company needed).
 * Sends e-mail from YOUR Gmail account when the server posts to this web app.
 *
 * Setup: script.google.com -> New project -> paste this file ->
 *   Project Settings -> Script properties -> add  RELAY_SECRET = <a long random string>
 *   Deploy -> New deployment -> type "Web app" -> Execute as: Me -> Who has access: Anyone -> Deploy.
 *   Authorize when asked, then copy the Web app URL.
 * In Render set MAIL_RELAY_URL = that URL and MAIL_RELAY_SECRET = the same RELAY_SECRET.
 * Limit: about 100 e-mails a day on a free Gmail account.
 */
function doPost(e) {
  var out = function (obj) {
    return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
  };
  try {
    var data = JSON.parse(e.postData.contents);
    var secret = PropertiesService.getScriptProperties().getProperty('RELAY_SECRET');
    if (!secret || data.secret !== secret) return out({ ok: false, error: 'forbidden' });
    if (!data.to || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(data.to)) return out({ ok: false, error: 'bad recipient' });
    MailApp.sendEmail({ to: data.to, subject: String(data.subject || '').slice(0, 200), body: String(data.body || '') });
    return out({ ok: true });
  } catch (err) {
    return out({ ok: false, error: String(err) });
  }
}
