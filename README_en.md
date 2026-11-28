# wechat-article-backup

[中文](README.md) | English

An [Agent Skills](https://agentskills.io)–standard skill (plus plain scripts) for Claude Code, Hermes Agent, Codex and other AI agents, for backing up the articles of **your own WeChat Official Account (微信公众号)** to local, offline HTML.

用于将**你自己的微信公众号**文章备份为本地离线 HTML 的智能体技能和脚本：保留正文、图片、代码、公式、视频、作者和发布时间，并支持增量更新。

## What you get

```
wechat_article_backups/
├── 001_2022-02-12_First article/
│   ├── 001_2022-02-12_First article.html   # original formatting, title, author, 原创 tag, date, link
│   ├── images/img_001.jpg …                 # every image, stored locally
│   └── videos/video_01.mp4 …                # embedded WeChat videos
├── 002_…/
├── articles.csv                             # number, date, title, author, account, 原创, link, file
├── index.html                               # table of contents
└── .wechat_backup_excluded.json             # posts deliberately skipped
```

- Articles are numbered oldest to newest. Later runs only add new articles and continue the numbering.
- The article body keeps WeChat's inline styles, so code blocks, formulas (SVG) and layout look like the original.
- These are skipped by default: short image posts (贴图), video posts (视频消息) and exact duplicates.
- WeChat's anti-bot verification page is detected and retried.

## Requirements

- Admin access to the Official Account, meaning you can log in to <https://mp.weixin.qq.com> by scanning a QR code.
- Python 3.9+ with `beautifulsoup4` (`pip install -r requirements.txt`).
- A browser where you can run a JavaScript snippet in the page: the article list and the video links are only available to a logged-in browser.

## Use with an AI agent

The skill is the [`skills/wechat-article-backup/`](skills/wechat-article-backup) folder (`SKILL.md` plus scripts), in the open [Agent Skills](https://agentskills.io) format. Your agent needs to be able to run shell commands; browser control is a bonus. Without it, the agent asks you to run two JavaScript snippets in your own browser's developer console, and their results are copied to your clipboard.

Get the repo:

```bash
git clone https://github.com/wenrongcao/wechat-article-backup.git
cd wechat-article-backup
```

Then copy or symlink the skill folder into your agent's skills directory:

| Agent | Install |
|---|---|
| Claude Code | `ln -s "$PWD/skills/wechat-article-backup" ~/.claude/skills/wechat-article-backup` |
| Hermes Agent | `ln -s "$PWD/skills/wechat-article-backup" ~/.hermes/skills/wechat-article-backup` |
| Other Agent Skills–compatible agents (Codex, Cursor, Gemini CLI, …) | Put it in the skills directory your agent's docs specify, or try the community installer `npx skills add wenrongcao/wechat-article-backup`, which supports many agents |
| Agents without skill support | Give it the contents of `SKILL.md` as instructions, and tell it where the scripts are |

> **Important: the QR login, the article listing and the video-link collection must all happen in the same browser, and that browser must be able to run JavaScript in the page.** The login lives in whichever browser scanned the code. If your agent has two browsers (for example a preview pane you can see that can only click, plus an automation browser that runs JavaScript), log in in the JavaScript one. It doesn't matter if you can't see it: the agent uses [`export_qr.js`](skills/wechat-article-backup/scripts/export_qr.js) to export that page's QR code as an image for you to scan.

Then ask your agent something like *"back up my WeChat articles to ~/wechat_article_backups"* or *"备份公众号新文章"*. It will ask you to scan the login QR code, list your articles, download them and report what was added. [`SKILL.md`](skills/wechat-article-backup/SKILL.md) has the exact workflow.

## Use by hand

1. Log in at <https://mp.weixin.qq.com>, open the browser's developer console on the logged-in page (its URL contains `token=`), and paste [`list_articles.js`](skills/wechat-article-backup/scripts/list_articles.js). The result is copied to your clipboard; save it as `list.json`.
2. Plan: `python3 skills/wechat-article-backup/scripts/backup.py plan list.json ~/wechat_article_backups ./cache`
3. If any article has videos, open each of those articles in the browser, run [`collect_videos.js`](skills/wechat-article-backup/scripts/collect_videos.js) in the console (the result is copied to the clipboard too), and merge the results into `cache/videos.json`.
4. Download: `python3 skills/wechat-article-backup/scripts/backup.py run ~/wechat_article_backups ./cache --videos cache/videos.json`

Run `backup.py` with no arguments to see every command (`plan`, `run`, `redo`, `index`).

Dates are written in UTC+8 (Beijing time). Set `WECHAT_BACKUP_TZ_HOURS` to use another offset, for example `WECHAT_BACKUP_TZ_HOURS=-8`. Keep the same setting for every run.

## Notes

- Back up only content you own or have permission to archive.
- The scripts use WeChat's web endpoints as they work today. If WeChat changes its pages, parts may need updating.
- Signed video links expire after a while, so download soon after collecting them.

## License

MIT
