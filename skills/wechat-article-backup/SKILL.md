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

Only back up content the user owns or has the right to archive. Don't paste article text into chat.

This skill works with any agent that can run shell commands (Claude Code, Hermes Agent, Codex, and others). Steps that touch the logged-in WeChat pages (login, listing, video links) come in two modes:

- **Browser mode:** the agent controls a browser (a built-in browser, a browser-automation MCP server, Playwright, etc.). The agent opens the pages and runs the JavaScript snippets in them.
- **Manual mode:** the agent has no browser control. Ask the user to open the page in their own browser, open the developer console (F12 or Cmd+Option+J), paste the snippet, and save the printed result to the file path you give them. The user is on that page for the QR login anyway.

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
1. **Log in.** Browser mode: open `https://mp.weixin.qq.com/` and show the page so the user can scan the login QR code with WeChat. Manual mode: ask the user to open it and scan it themselves. Never enter credentials.
   - If the user needs a larger QR code, don't re-fetch it: a new fetch makes a new login session. Instead, draw the QR `<img>` (the `scanloginqrcode?action=getqrcode` image) onto a canvas at about 8× with `imageSmoothingEnabled=false` and export `toDataURL('image/png')`. Save the decoded PNG, show or send it to the user, and delete it after login.
   - Wait until the page URL contains `token=`. In manual mode, ask the user to confirm that they're logged in.
2. **List articles.** Run the contents of `scripts/list_articles.js` in that logged-in page. In browser mode, use your page-JavaScript tool. In manual mode, the user pastes it into the console. In a DevTools console the script copies its result to the clipboard, so the user just pastes it into `CACHE/list.json`, or pastes it into the chat for you to save. A page-JavaScript tool returns a JSON string: `json.loads` it once before saving. It returns every published article, newest first. Save the JSON to `CACHE/list.json`. On later runs you may keep only the entries whose links aren't already in OUT's `articles.csv` (column `原文链接`) or `.wechat_backup_excluded.json`. `plan` skips known URLs anyway.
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
- If WeChat keeps serving the verification page, wait several minutes and re-run plan. The cache keeps pages that already succeeded.
