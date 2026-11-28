// Run on the WeChat login page (https://mp.weixin.qq.com/) in the SAME browser that will later run
// list_articles.js. It copies the login QR code that is already on the page (no re-fetch, so the code stays
// tied to this browser's login session) onto a canvas and returns it as a PNG data URL:
//   "data:image/png;base64,...."
// Decode it to a .png file and show or send it to the user to scan. Scanning logs in THIS browser.
// SCALE 3 gives a sharp ~1400 px image; lower it if your tool limits the size of returned values.
const SCALE = 3;
const img = [...document.images]
  .filter(i => i.naturalWidth >= 100 && Math.abs(i.naturalWidth - i.naturalHeight) < 5
    && (i.src.includes('scanloginqrcode') || i.getBoundingClientRect().width > 50))
  .sort((a, b) => (b.src.includes('scanloginqrcode') - a.src.includes('scanloginqrcode')) || b.naturalWidth - a.naturalWidth)[0];
if (!img) {
  'NO_QR_FOUND: open https://mp.weixin.qq.com/ (logged out) and wait for the QR code to appear';
} else {
  const c = document.createElement('canvas');
  c.width = img.naturalWidth * SCALE;
  c.height = img.naturalHeight * SCALE;
  const ctx = c.getContext('2d');
  ctx.imageSmoothingEnabled = false;
  ctx.fillStyle = '#fff';
  ctx.fillRect(0, 0, c.width, c.height);
  ctx.drawImage(img, 0, 0, c.width, c.height);
  c.toDataURL('image/png');
}
