# wechat-article-backup

[中文](README.md) | English

A [Claude Code](https://claude.com/claude-code) skill (plus plain scripts) for backing up the articles of **your own WeChat Official Account (微信公众号)** to local, offline HTML.

用于将**你自己的微信公众号**文章备份为本地离线 HTML 的 Claude Code 技能和脚本：保留正文、图片、代码、公式、视频、作者和发布时间，并支持增量更新。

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

## Use with Claude Code

Copy or symlink the skill into your skills folder:

```bash
git clone https://github.com/wenrongcao/wechat-article-backup.git
ln -s "$PWD/wechat-article-backup/skills/wechat-article-backup" ~/.claude/skills/wechat-article-backup
```

Then ask Claude Code something like *"back up my WeChat articles to ~/wechat_article_backups"* or *"备份公众号新文章"*. Claude opens the login page for you to scan, lists your articles, downloads them and reports what was added. Follow [`SKILL.md`](skills/wechat-article-backup/SKILL.md) for the exact workflow.

## Use by hand

1. Log in at <https://mp.weixin.qq.com>, open the browser's developer console on the logged-in page (its URL contains `token=`), paste [`list_articles.js`](skills/wechat-article-backup/scripts/list_articles.js), and save the printed JSON as `list.json`.
2. Plan: `python3 skills/wechat-article-backup/scripts/backup.py plan list.json ~/wechat_article_backups ./cache`
3. If any article has videos, open each of those articles in the browser, run [`collect_videos.js`](skills/wechat-article-backup/scripts/collect_videos.js) in the console, and merge the results into `cache/videos.json`.
4. Download: `python3 skills/wechat-article-backup/scripts/backup.py run ~/wechat_article_backups ./cache --videos cache/videos.json`

Run `backup.py` with no arguments to see every command (`plan`, `run`, `redo`, `index`).

Dates are written in UTC+8 (Beijing time). Set `WECHAT_BACKUP_TZ_HOURS` to use another offset, for example `WECHAT_BACKUP_TZ_HOURS=-8`. Keep the same setting for every run.

## Notes

- Back up only content you own or have permission to archive.
- The scripts use WeChat's web endpoints as they work today. If WeChat changes its pages, parts may need updating.
- Signed video links expire after a while, so download soon after collecting them.

## License

MIT
