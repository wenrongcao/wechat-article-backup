---
name: wechat-article-backup
description: Download and back up the articles of your own WeChat Official Account (微信公众号) to local HTML folders — full text, images, code, equations, embedded videos, author, date — and add newly published articles to an existing backup. Use when the user asks to back up, download, archive or update their WeChat / 公众号 articles (e.g. "back up my wechat articles", "download the new wechat articles", "备份公众号文章").
license: MIT
compatibility: Any agent that supports Agent Skills (agentskills.io) and can run shell commands. Needs Python 3.9+ with beautifulsoup4 and network access. Browser control is optional — without it the user runs two JavaScript snippets in their own browser console.
---

# WeChat article backup

Backs up the articles of an Official Account **the user manages** into a backup folder (OUT). If the user hasn't said where, ask, and suggest `~/wechat_article_backups/`. Reuse the same folder on later runs so new articles are appended.

The scripts live next to this file in `scripts/` (call it SKILL_DIR below):

- `scripts/list_articles.js` lists every published article. It needs the user's logged-in admin backend.
- `scripts/backup.py` plans, downloads and renders articles, and updates `articles.csv` and `index.html`. Its docstring has full usage.
- `scripts/collect_videos.js` collects signed MP4 links for embedded videos from an article page.
- `scripts/export_qr.js` exports the login QR code from the page as a PNG data URL, so the user can scan a browser they can't see.

Only back up content the user owns or has the right to archive. Don't paste article text into chat.

This skill works with any agent that can run shell commands (Claude Code, Hermes Agent, Codex, and others).

### The one-browser rule (read this first)

The WeChat login lives in the cookies of **whichever browser scanned the QR code**. Logging in, listing articles (`list_articles.js`) and collecting video links (`collect_videos.js`) must all happen in **the same browser**, and that browser must be able to **run JavaScript in the page**.

Many agents have more than one browser: a preview pane the user can see but that can only click and type, plus a separate automation or headless browser that can run JavaScript. If the user scans the QR code in the preview pane, the JavaScript browser is still logged out and listing fails. Don't do that. Pick the mode that fits your tools:

- **Browser mode:** you have a browser that can run page JavaScript (an automation browser, Playwright, a browser MCP server, a built-in browser with JS). Do the login **in that browser**, even if the user can't see it. Bring its QR code to the user with `scripts/export_qr.js` (step 1), or with a screenshot of that browser.
- **Manual mode:** none of your browsers can run page JavaScript. The user does everything in their own normal browser: they scan the QR code there, open the developer console (F12 or Cmd+Option+J), paste each snippet, and paste the result back to you. The snippets copy their output to the clipboard automatically.

## Backup scheme (keep it consistent between runs)

- One folder per article: `NNN_YYYY-MM-DD_title/` containing `NNN_YYYY-MM-DD_title.html`, `images/img_XXX.*` and `videos/video_NN.mp4`.
- Numbering runs oldest to newest. New articles continue after the highest `编号` in `articles.csv`. Never renumber existing folders unless the user asks.
- Dates use the backend's send time in UTC+8 (Beijing time), the time zone WeChat uses in China. Set the environment variable `WECHAT_BACKUP_TZ_HOURS` (e.g. `-8`) for another offset, and keep the same setting for every run.
- The article header shows the 原创 tag, 作者 (from the page's `var author`, so it can differ per article), 公众号, date, and 原文链接.
- `articles.csv` (UTF-8 with BOM) is the source of truth. `index.html` is always rebuilt from it.
- `.wechat_backup_excluded.json` in OUT lists URLs deliberately left out, so they're never proposed again. Excluded by default:
  - short image posts (贴图, `item_show_type 8`), which are often summaries of a longer article published alongside;
  - video posts (视频消息, `item_show_type 5`);
  - exact duplicates (same title and same text).

  Ask the user if they want any of these kept.

## Workflow

Use a temporary working folder for the cache (CACHE), e.g. your scratch or temp directory. Run python with `-I`.

0. **Setup.** `backup.py` needs BeautifulSoup. Check with `python3 -I -c "import bs4"`, and if it's missing run `python3 -m pip install --quiet beautifulsoup4`.
1. **Log in.** Never enter credentials; the user only scans a QR code with WeChat.
   - **Browser mode:** in your JavaScript-capable browser, open `https://mp.weixin.qq.com/` and wait for the QR code. If the user can see that browser, they scan it there. Otherwise run `scripts/export_qr.js` in the page; it returns a `data:image/png;base64,...` string built from the QR image already on the page. Don't download the QR URL separately: a new fetch creates a different login session. Decode it, e.g. `python3 -c "import base64,sys; open(sys.argv[2],'wb').write(base64.b64decode(open(sys.argv[1]).read().split(',',1)[1]))" qr.txt qr.png`, then show or send `qr.png` to the user, or give them its path. A screenshot of that same browser works too. Delete the image after login.
   - **Manual mode:** ask the user to open `https://mp.weixin.qq.com/` in their own browser and scan the QR code.
   - The QR code expires after a few minutes. If the user is too slow, reload the login page and export it again.
   - Logged in means the page URL contains `token=`. In browser mode, check this in the same JavaScript browser (`location.href`); the page redirects by itself about a second after the user confirms on their phone. In manual mode, ask the user to confirm.
2. **List articles.** Run the contents of `scripts/list_articles.js` in that logged-in page, in the same browser that logged in. In browser mode, use your page-JavaScript tool. In manual mode, the user pastes it into the console. In a DevTools console the script copies its result to the clipboard, so the user just pastes it into `CACHE/list.json`, or pastes it into the chat for you to save. A page-JavaScript tool returns a JSON string: `json.loads` it once before saving. It returns every published article, newest first. Save the JSON to `CACHE/list.json`. On later runs you may keep only the entries whose links aren't already in OUT's `articles.csv` (column `原文链接`) or `.wechat_backup_excluded.json`. `plan` skips known URLs anyway.
3. **Plan.** `python3 -I SKILL_DIR/scripts/backup.py plan CACHE/list.json OUT CACHE`. This fetches the public article pages, which are cached in `CACHE/raw/` and retried automatically if WeChat serves its anti-bot verification page. It prints the articles to add, with their future numbers and video ids, and the ones skipped and why. Show the user that list and confirm before downloading if anything looks off.
4. **Videos** (only if any planned article lists `videos=[...]`). For each such article, open its URL in the browser and run `scripts/collect_videos.js`; in manual mode the user does this in their console for each article. The result is copied to their clipboard, and they paste it back to you. Merge the results into `CACHE/videos.json` (`{"wxv_...": "<url>"}`). WeChat withholds these links from plain HTTP requests, and the signed links expire, so run step 5 soon after.
5. **Download.** `python3 -I SKILL_DIR/scripts/backup.py run OUT CACHE --videos CACHE/videos.json` (omit `--videos` if there are none). It appends each article to `articles.csv` as it goes, records skipped items in the exclusion file, and rebuilds `index.html`.
6. **Verify and report.** For each new folder, check:
   - the number of images, and that there were 0 failed images (`CACHE/report.json`);
   - that every expected video is a real MP4 (`file .../videos/*.mp4`) and the HTML has `<video src="videos/...">` with no leftover `data-mpvid` iframe;
   - that the body text isn't trivially short;
   - the author and date in the header.

   Report the new numbers, titles, authors, and image and video counts.

## Fixes

- If a video failed (its URL expired), re-collect it with step 4, then run `backup.py redo OUT CACHE <article url> --videos CACHE/videos.json`. This regenerates that one article in place.
- If the user wants an excluded item after all, remove its URL from `.wechat_backup_excluded.json` and re-run plan/run. Image and video posts have no `js_content` body, and `backup.py` refuses them. Supporting them needs new rendering code: image posts carry their text in `content_noencode` and images in `picture_page_info_list[].cdn_url`, and video posts carry a `video_id` and a caption in `desc`.
- If `list_articles.js` fails with a `token` match error, or the backend redirects to the login page, the browser running it isn't logged in. You probably logged in through a different browser (for example a preview pane). Log in again in the JavaScript browser (step 1).
- If WeChat keeps serving the verification page, wait several minutes and re-run plan. The cache keeps pages that already succeeded.
