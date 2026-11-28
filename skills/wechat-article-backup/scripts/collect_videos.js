// Run on a public article page (https://mp.weixin.qq.com/s/...) opened in a browser.
// WeChat's play-URL API withholds MP4 links from plain HTTP requests, but the page's player
// receives signed links. This scrolls so every lazy player loads, then returns {"wxv_...": "<signed mp4 url>"}.
// Signed links expire after a while: download soon after collecting.
for (let y = 0; y < document.body.scrollHeight; y += 600) {
  window.scrollTo(0, y);
  await new Promise(r => setTimeout(r, 150));
}
await new Promise(r => setTimeout(r, 2500));
Object.fromEntries([...document.querySelectorAll('video')]
  .map(v => v.currentSrc || v.src)
  .filter(s => s.includes('vid='))
  .map(s => [new URL(s).searchParams.get('vid'), s]))
