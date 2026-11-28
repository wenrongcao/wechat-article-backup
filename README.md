# wechat-article-backup

中文 | [English](README_en.md)

这是一个遵循开放标准 [Agent Skills](https://agentskills.io) 的技能（也可以直接运行其中的脚本），可在 Claude Code、Hermes Agent、Codex 等支持该标准的 AI 智能体中使用，帮你把**你自己的微信公众号**文章备份成本地离线 HTML。备份保留正文、图片、代码、公式、视频、作者和发布时间，并支持增量更新。

## 备份结果

```
wechat_article_backups/
├── 001_2022-02-12_第一篇文章/
│   ├── 001_2022-02-12_第一篇文章.html   # 保留原排版，含标题、作者、原创标记、发布时间和原文链接
│   ├── images/img_001.jpg …             # 所有图片均保存在本地
│   └── videos/video_01.mp4 …            # 文中嵌入的微信视频
├── 002_…/
├── articles.csv                         # 编号、发布时间、标题、作者、公众号、原创、原文链接、文件路径
├── index.html                           # 文章目录
└── .wechat_backup_excluded.json         # 刻意跳过的文章
```

- 文章按发布时间从早到晚编号。之后再运行时只添加新文章，编号接着往后排。
- 正文保留微信的内联样式，代码块、公式（SVG）和版式与原文一致。
- 默认跳过短图文（贴图）、视频消息和完全重复的文章。
- 遇到微信的反爬"环境异常"验证页时会自动识别并重试。

## 环境要求

- 你是该公众号的管理员，能扫码登录 <https://mp.weixin.qq.com>。
- Python 3.9 及以上，并安装 `beautifulsoup4`（`pip install -r requirements.txt`）。
- 一个能在网页里运行 JavaScript 片段的浏览器：文章列表和视频地址只有已登录的浏览器才能拿到。

## 在 AI 智能体中使用

技能本体是 [`skills/wechat-article-backup/`](skills/wechat-article-backup) 文件夹（`SKILL.md` 加脚本），符合 [Agent Skills](https://agentskills.io) 开放标准。智能体需要能运行命令行，最好还能控制浏览器。没有浏览器控制时，智能体会请你在自己浏览器的开发者控制台里运行两段 JavaScript，结果会自动复制到剪贴板。

先下载仓库：

```bash
git clone https://github.com/wenrongcao/wechat-article-backup.git
cd wechat-article-backup
```

然后把技能文件夹复制或软链接到你所用智能体的技能目录：

| 智能体 | 安装方式 |
|---|---|
| Claude Code | `ln -s "$PWD/skills/wechat-article-backup" ~/.claude/skills/wechat-article-backup` |
| Hermes Agent | `ln -s "$PWD/skills/wechat-article-backup" ~/.hermes/skills/wechat-article-backup` |
| 其他支持 Agent Skills 的智能体（Codex、Cursor、Gemini CLI 等） | 放到该智能体文档规定的技能目录；也可以试试社区工具 `npx skills add wenrongcao/wechat-article-backup`，它支持多种智能体 |
| 不支持技能的智能体 | 把 `SKILL.md` 的内容作为指令发给它，并告诉它脚本所在路径 |

> **重要：扫码登录、列出文章和获取视频地址必须在同一个浏览器里完成，而且这个浏览器要能在网页中运行 JavaScript。** 登录状态保存在扫码的那个浏览器里。如果智能体有两个浏览器（例如一个你能看到但只能点击的预览窗格，和一个能运行 JavaScript 的自动化浏览器），要在能运行 JavaScript 的那个里登录。看不到它也没关系：智能体会用 [`export_qr.js`](skills/wechat-article-backup/scripts/export_qr.js) 把它页面上的二维码导出成图片给你扫。

然后对智能体说类似这样的话：*"把我的公众号文章备份到 ~/wechat_article_backups"* 或 *"备份公众号新文章"*。智能体会请你扫码登录，列出你的文章，下载后告诉你新增了哪些。完整流程见 [`SKILL.md`](skills/wechat-article-backup/SKILL.md)。

## 手动使用

1. 在 <https://mp.weixin.qq.com> 扫码登录，在登录后的页面（网址里带有 `token=`）打开浏览器的开发者控制台，粘贴 [`list_articles.js`](skills/wechat-article-backup/scripts/list_articles.js) 并运行。结果会自动复制到剪贴板，把它粘贴保存为 `list.json`。
2. 生成下载计划：`python3 skills/wechat-article-backup/scripts/backup.py plan list.json ~/wechat_article_backups ./cache`
3. 如果有文章包含视频，在浏览器中逐篇打开这些文章，在控制台运行 [`collect_videos.js`](skills/wechat-article-backup/scripts/collect_videos.js)（结果同样会复制到剪贴板），把结果合并保存到 `cache/videos.json`。
4. 下载：`python3 skills/wechat-article-backup/scripts/backup.py run ~/wechat_article_backups ./cache --videos cache/videos.json`

不带参数运行 `backup.py` 可以查看全部命令（`plan`、`run`、`redo`、`index`）。

发布时间默认按北京时间（UTC+8）记录。如需其他时区，设置环境变量 `WECHAT_BACKUP_TZ_HOURS`，例如 `WECHAT_BACKUP_TZ_HOURS=-8`。每次运行请保持同一设置。

## 注意事项

- 只备份你拥有或有权存档的内容。
- 脚本依赖微信网页端当前的接口和页面结构，微信改版后部分功能可能需要更新。
- 视频的签名地址会过期，收集后请尽快下载。

## 许可证

MIT
