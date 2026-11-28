// Run in the logged-in WeChat Official Account backend (any mp.weixin.qq.com page whose URL has token=...).
// Works from an agent's page-JavaScript tool or pasted into the DevTools console.
// Returns a JSON string: [{t: title, l: link, c: create_time, s: sent_time, d: is_deleted}, ...] for every
// published article (each publish can hold several articles). Save it as LIST_JSON for backup.py.
const tokenMatch = location.href.match(/token=(\d+)/);
if (!tokenMatch) {
  throw new Error('NOT_LOGGED_IN: this browser has no WeChat backend session (no token= in the URL). ' +
    'Log in by scanning the QR code IN THIS SAME BROWSER (see export_qr.js), then run this again.');
}
const token = tokenMatch[1];
const all = [];
for (let begin = 0; begin < 2000; begin += 10) {
  const r = await fetch(`/cgi-bin/appmsgpublish?sub=list&search_field=null&begin=${begin}&count=10&query=&type=101_1&free_publish_type=1&sub_action=list_ex&token=${token}&lang=zh_CN&f=json&ajax=1`, {credentials: 'include'});
  const j = await r.json();
  if (j.base_resp.ret !== 0) { all.push({err: j.base_resp, begin}); break; }
  const pp = JSON.parse(j.publish_page);
  if (!pp.publish_list.length) break;
  for (const p of pp.publish_list) {
    if (!p.publish_info) continue;
    const info = JSON.parse(p.publish_info);
    const sent = info.sent_info?.time || null;
    for (const a of (info.appmsgex || [])) all.push({t: a.title, l: a.link, c: a.create_time, s: sent, d: a.is_deleted});
  }
  await new Promise(res => setTimeout(res, 600));
}
const out = JSON.stringify(all);
// In a browser's DevTools console, copy() puts the result on the clipboard: paste it into list.json.
if (typeof copy === 'function') { copy(out); console.log(`Copied ${all.length} articles to the clipboard.`); }
out
