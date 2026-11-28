"""Incrementally back up WeChat Official Account articles as self-contained local HTML folders.

Backup folder layout (OUT):
    NNN_YYYY-MM-DD_title/NNN_YYYY-MM-DD_title.html   article page (title, author, account, 原创, date, link)
    NNN_YYYY-MM-DD_title/images/img_XXX.ext           every image, referenced locally
    NNN_YYYY-MM-DD_title/videos/video_NN.mp4          embedded WeChat videos (when URLs were collected)
    articles.csv                                       one row per article (the source of truth for numbering)
    index.html                                         table of contents, rebuilt from articles.csv
    .wechat_backup_excluded.json                       URLs deliberately left out (never re-proposed)

Dates use UTC+8 (Beijing time, as WeChat shows them in China) unless the environment variable
WECHAT_BACKUP_TZ_HOURS sets another offset. Numbering is oldest -> newest and continues after the
highest number already in articles.csv.

usage:
    python3 -I backup.py plan LIST_JSON OUT CACHE_DIR
        Fetch (and cache) every article in LIST_JSON that is not yet backed up or excluded, classify it,
        and write CACHE_DIR/plan.json listing the articles to add and the video ids that need signed URLs.
    python3 -I backup.py run OUT CACHE_DIR [--videos VIDEOS_JSON]
        Back up the articles in CACHE_DIR/plan.json, append them to articles.csv, rebuild index.html.
    python3 -I backup.py redo OUT CACHE_DIR ARTICLE_URL [--videos VIDEOS_JSON]
        Regenerate one already-backed-up article in place (same number/folder), e.g. after collecting videos.
    python3 -I backup.py index OUT
        Rebuild index.html from articles.csv.

LIST_JSON is the array dumped by list_articles.js: [{"t": title, "l": link, "c": create_time, "s": sent_time}, ...]
VIDEOS_JSON maps "wxv_..." -> signed mp4 URL (collected with collect_videos.js in a logged-in browser).
"""
import csv
import hashlib
import html
import json
import os
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta

from bs4 import BeautifulSoup

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126.0 Safari/537.36")
TZ_HOURS = float(os.environ.get("WECHAT_BACKUP_TZ_HOURS", "8"))
BJ = timezone(timedelta(hours=TZ_HOURS))
TZ_LABEL = "北京时间" if TZ_HOURS == 8 else f"UTC{TZ_HOURS:+g}"
IMG_URL_RE = re.compile(r'https?://mmbiz\.q(?:pic|logo)\.cn/[^\s"\'()<>]+')
CSV_HEADER = ["编号", f"发布时间（{TZ_LABEL}）", "标题", "作者", "公众号", "原创", "原文链接", "文件"]
EXCLUDED_FILE = ".wechat_backup_excluded.json"
VIDEOS = {}


# ---------------------------------------------------------------- fetching

def get(url, binary=False, tries=4, referer=None):
    headers = {"User-Agent": UA}
    if referer:
        headers["Referer"] = referer
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as r:
                data = r.read()
                return (data, r.headers.get("Content-Type", "")) if binary else data.decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            print(f"    retry {i + 1} {url[:80]}: {e}", flush=True)
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"failed: {url}")


def is_verify_page(page):
    """WeChat's anti-bot "环境异常 / 完成验证" interstitial, served instead of the article."""
    return "secitptpage/verify" in page and 'id="js_content"' not in page


def article_id(url):
    return url.rstrip("/").rsplit("/", 1)[1]


def cached_page(url, cache_dir):
    os.makedirs(os.path.join(cache_dir, "raw"), exist_ok=True)
    path = os.path.join(cache_dir, "raw", article_id(url) + ".html")
    if os.path.exists(path) and os.path.getsize(path) >= 50000:
        page = open(path, encoding="utf-8").read()
        if not is_verify_page(page):
            return page
    for i in range(5):
        page = get(url)
        if not is_verify_page(page):
            break
        print(f"    verification page, waiting before retry {i + 1}: {url}", flush=True)
        time.sleep(30 * (i + 1))
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)
    time.sleep(2)
    return page


def show_type(page):
    m = re.search(r"item_show_type\s*=\s*['\"]?(\d+)|item_show_type:\s*'(\d+)'", page)
    return next((g for g in (m.groups() if m else []) if g), "0")


def video_ids(page):
    c = BeautifulSoup(page, "html.parser").find(id="js_content")
    return [f["data-mpvid"] for f in c.find_all("iframe", attrs={"data-mpvid": True})] if c else []


def content_text(page_or_html):
    c = BeautifulSoup(page_or_html, "html.parser").find(id="js_content")
    return re.sub(r"\s+", "", c.get_text()) if c else ""


# ---------------------------------------------------------------- local assets

def safe_name(s, n=60):
    return re.sub(r'[\\/:*?"<>|\n\r\t]', "_", s).strip(" .")[:n]


def js_unescape(s):
    s = re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), s)
    s = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), s)
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "r": "", "t": "\t"}.get(m.group(1), m.group(1)), s)


class AssetStore:
    def __init__(self, art_dir):
        self.art_dir, self.map, self.n, self.failed = art_dir, {}, 0, []
        self.nv, self.failed_videos = 0, []

    def local(self, url):
        url = html.unescape(url)
        if url in self.map:
            return self.map[url]
        try:
            data, ctype = get(url, binary=True)
        except RuntimeError:
            self.failed.append(url)
            self.map[url] = url
            return url
        m = re.search(r"wx_fmt=(\w+)", url)
        ext = (m.group(1) if m else ctype.split("/")[-1].split(";")[0]) or "jpg"
        ext = {"jpeg": "jpg", "other": "jpg", "svg+xml": "svg"}.get(ext.lower(), ext.lower())
        self.n += 1
        os.makedirs(os.path.join(self.art_dir, "images"), exist_ok=True)
        fname = f"img_{self.n:03d}.{ext}"
        with open(os.path.join(self.art_dir, "images", fname), "wb") as f:
            f.write(data)
        self.map[url] = f"images/{fname}"
        return self.map[url]

    def local_video(self, vid):
        url = VIDEOS.get(vid)
        if not url:
            self.failed_videos.append(vid)
            return None
        vdir = os.path.join(self.art_dir, "videos")
        os.makedirs(vdir, exist_ok=True)
        fname = f"video_{self.nv + 1:02d}.mp4"
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": "https://mp.weixin.qq.com/"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r, open(os.path.join(vdir, fname), "wb") as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
            with open(os.path.join(vdir, fname), "rb") as f:
                if b"ftyp" not in f.read(64):
                    raise RuntimeError("not an mp4 (signed URL probably expired)")
        except Exception as e:  # noqa: BLE001
            print(f"    video failed {vid}: {e}", flush=True)
            self.failed_videos.append(vid)
            return None
        self.nv += 1
        return f"videos/{fname}"


def localize_videos(root, store, soup):
    for tag in root.find_all("iframe", attrs={"data-mpvid": True}):
        src = store.local_video(tag["data-mpvid"])
        if not src:
            continue  # keep the online player iframe (src set from data-src below)
        video = soup.new_tag("video", controls="", preload="metadata", src=src)
        video["style"] = "width:100%;height:auto;display:block;background:#000;"
        cover = urllib.parse.unquote(tag.get("data-cover", ""))
        if cover:
            video["poster"] = store.local(re.sub(r"^http:", "https:", cover))
        tag.replace_with(video)


def localize_attrs(root, store):
    for tag in root.find_all(True):
        if tag.name == "img":
            src = tag.get("data-src") or tag.get("src") or ""
            if src.startswith("//"):
                src = "https:" + src
            if src.startswith("http"):
                tag["src"] = store.local(src)
                tag.attrs.pop("data-src", None)
        for attr in ("style", "href", "xlink:href", "data-lazy-bgimg", "background"):
            v = tag.get(attr)
            if isinstance(v, str) and IMG_URL_RE.search(v):
                if attr == "href" and tag.name == "a":
                    continue  # leave real hyperlinks alone
                tag[attr] = IMG_URL_RE.sub(lambda m: store.local(m.group(0)), v)
        if tag.get("data-src") and tag.name in ("iframe", "video"):
            tag["src"] = tag["data-src"]


# ---------------------------------------------------------------- page building

BASE_CSS = """
body{margin:0;background:#fff;color:rgba(0,0,0,.9);font-family:-apple-system,BlinkMacSystemFont,"Helvetica Neue","PingFang SC","Hiragino Sans GB","Microsoft YaHei UI","Microsoft YaHei",Arial,sans-serif;}
.rich_media_area_primary{max-width:677px;margin:0 auto;padding:20px 16px 40px;}
.rich_media_title{font-size:22px;line-height:1.4;font-weight:500;margin:0 0 14px;}
.rich_media_meta_list{font-size:15px;color:rgba(0,0,0,.5);margin-bottom:22px;line-height:1.6;}
.rich_media_meta_list span{margin-right:10px;}
.rich_media_meta_list a{color:#576b95;text-decoration:none;}
.rich_media_content{font-size:17px;line-height:1.6;overflow-wrap:break-word;word-wrap:break-word;text-align:justify;position:relative;}
.rich_media_content *{max-width:100%!important;box-sizing:border-box!important;}
.rich_media_content img{height:auto!important;}
.rich_media_content p{clear:both;min-height:1em;margin:0;}
.rich_media_content pre,.rich_media_content code{white-space:pre-wrap;}
.rich_media_content .code-snippet__fix{overflow-x:auto;}
.original_tag{border:1px solid rgba(0,0,0,.3);border-radius:3px;padding:0 4px;font-size:13px;}
.rich_media_area_primary table td,.rich_media_area_primary table th{border-bottom:1px solid #eee;padding:6px 8px;text-align:left;font-size:15px;}
.picture_post_text{white-space:pre-wrap;font-size:17px;line-height:1.8;margin-bottom:20px;}
.picture_post_imgs img{display:block;width:100%;margin:0 0 12px;}
"""


def build_page(title, date_str, author, account, url, body_html, extra_css="", original=False):
    meta = []
    if original:
        meta.append('<span class="original_tag">原创</span>')
    if author:
        meta.append(f'<span id="js_author_name">作者：{html.escape(author)}</span>')
    if account:
        meta.append(f'<span id="js_name">公众号：{html.escape(account)}</span>')
    meta.append(f'<span id="publish_time">{html.escape(date_str)}</span>')
    meta.append(f'<span><a href="{html.escape(url)}">原文链接</a></span>')
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>{BASE_CSS}</style>
{extra_css}
</head>
<body>
<div class="rich_media_area_primary">
<h1 class="rich_media_title">{html.escape(title)}</h1>
<div class="rich_media_meta_list">{''.join(meta)}</div>
{body_html}
</div>
</body>
</html>
"""


def page_styles(soup):
    """Keep the page's own <style> rules for code snippets / content (WeChat ships them inline)."""
    keep = [st.string or "" for st in soup.find_all("style")]
    keep = [t for t in keep if "code-snippet" in t or "rich_media_content" in t or "mjx" in t.lower()]
    return "".join(f"<style>{t}</style>\n" for t in keep)


def page_meta(page, soup):
    m = re.search(r'var nickname = htmlDecode\("([^"]*)"\)', page)
    account = html.unescape(m.group(1)) if m else ""
    m = re.search(r'var author = "([^"]*)"', page)
    author = html.unescape(m.group(1)) if m else ""
    if not author:
        m = re.search(r"\bauthor: '([^']+)'", page)
        author = js_unescape(m.group(1)) if m else ""
    if not author:
        el = soup.find(id="js_author_name_text") or soup.find(id="js_author_name")
        author = el.get_text(strip=True) if el else ""
    m = re.search(r'copyright_stat = "(\d+)"', page)
    return author, account, bool(m and m.group(1) == "1")


def write_article(n, item, page, out_dir, art_dir_name=None):
    """Render one article into OUT/<NNN_date_title>/ and return its articles.csv row + stats."""
    dt = datetime.fromtimestamp(item["s"] or item["c"], BJ)
    base = art_dir_name or f"{n:03d}_{dt:%Y-%m-%d}_{safe_name(item['t'])}"
    art_dir = os.path.join(out_dir, base)
    if os.path.isdir(art_dir):
        shutil.rmtree(art_dir)  # regenerate cleanly so no stale images remain
    os.makedirs(art_dir)
    store = AssetStore(art_dir)
    soup = BeautifulSoup(page, "html.parser")
    author, account, original = page_meta(page, soup)

    content = soup.find(id="js_content")
    if content is None:
        raise RuntimeError(f"no article body (show_type {show_type(page)}): {item['l']}")
    content.attrs.pop("style", None)  # the page hides the body until its JS runs
    localize_videos(content, store, soup)
    localize_attrs(content, store)
    for s in content.find_all("script"):
        s.decompose()
    body = str(content)

    date_str = dt.strftime(f"%Y年%m月%d日 %H:%M（{TZ_LABEL}）")
    with open(os.path.join(art_dir, base + ".html"), "w", encoding="utf-8") as f:
        f.write(build_page(item["t"], date_str, author, account, item["l"], body, page_styles(soup), original))
    row = [n, f"{dt:%Y-%m-%d %H:%M}", item["t"], author, account, "是" if original else "否", item["l"],
           f"{base}/{base}.html"]
    stats = {"images": store.n, "failed_images": store.failed, "videos": store.nv,
             "failed_videos": store.failed_videos, "pre": body.count("<pre"), "svg": body.count("<svg"),
             "chars": len(BeautifulSoup(body, "html.parser").get_text())}
    return row, stats


# ---------------------------------------------------------------- csv / index / exclusions

def read_csv(out_dir):
    path = os.path.join(out_dir, "articles.csv")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    return rows[1:]


def write_csv(out_dir, rows):
    rows = sorted(rows, key=lambda r: int(r[0]))
    with open(os.path.join(out_dir, "articles.csv"), "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(CSV_HEADER)
        w.writerows(rows)


def write_index(out_dir):
    rows = sorted(read_csv(out_dir), key=lambda r: int(r[0]))
    trs = "".join(
        f'<tr><td>{r[0]}</td><td>{r[1][:10]}</td><td><a href="{html.escape(r[7])}">{html.escape(r[2])}</a></td>'
        f'<td>{html.escape(r[3])}</td><td>{"原创" if r[5] == "是" else ""}</td></tr>' for r in rows)
    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(build_page("文章目录", f"共 {len(rows)} 篇，按发布时间从早到晚排列", "", "", "#",
                           '<table class="rich_media_content" style="width:100%;border-collapse:collapse">'
                           '<tr><th>#</th><th>日期</th><th>标题</th><th>作者</th><th>原创</th></tr>' + trs + "</table>"))


def load_excluded(out_dir):
    path = os.path.join(out_dir, EXCLUDED_FILE)
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}


def save_excluded(out_dir, excluded):
    with open(os.path.join(out_dir, EXCLUDED_FILE), "w", encoding="utf-8") as f:
        json.dump(excluded, f, ensure_ascii=False, indent=1)


# ---------------------------------------------------------------- commands

def cmd_plan(list_json, out_dir, cache_dir):
    items = json.load(open(list_json, encoding="utf-8"))
    rows = read_csv(out_dir)
    have = {r[6] for r in rows}
    texts_by_title = {}
    for r in rows:
        texts_by_title.setdefault(r[2], []).append(os.path.join(out_dir, r[7]))
    excluded = load_excluded(out_dir)
    todo, skipped, new_titles = [], [], {}
    for it in sorted(items, key=lambda a: a["s"] or a["c"]):
        if it["l"] in have or it["l"] in excluded or it.get("d"):
            continue
        page = cached_page(it["l"], cache_dir)
        st = show_type(page)
        reason = None
        if is_verify_page(page):
            reason = "blocked by WeChat verification page (re-run plan later)"
        elif st == "8" or (st != "0" and 'id="js_content"' not in page and "picture_page_info_list" in page):
            reason = "image post (贴图) - excluded by default"
        elif st == "5":
            reason = "video post (视频消息) - excluded by default"
        elif 'id="js_content"' not in page:
            reason = f"no article body (show_type {st})"
        else:
            text = content_text(page)
            for path in texts_by_title.get(it["t"], []):
                if os.path.exists(path) and content_text(open(path, encoding="utf-8").read()) == text:
                    reason = "duplicate of an article already backed up"
            if it["t"] in new_titles and new_titles[it["t"]] == text:
                reason = "duplicate of another new article"
            new_titles.setdefault(it["t"], text)
        if reason:
            skipped.append({"title": it["t"], "url": it["l"], "reason": reason})
        else:
            todo.append({**it, "vids": video_ids(page)})
    plan = {"todo": todo, "skipped": skipped,
            "next_number": max((int(r[0]) for r in rows), default=0) + 1}
    os.makedirs(cache_dir, exist_ok=True)
    with open(os.path.join(cache_dir, "plan.json"), "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=1)
    print(f"next number: {plan['next_number']}")
    print(f"to add ({len(todo)}):")
    for i, it in enumerate(todo):
        dt = datetime.fromtimestamp(it["s"] or it["c"], BJ)
        print(f"  {plan['next_number'] + i:03d} {dt:%Y-%m-%d} {it['t']}  videos={it['vids']}  {it['l']}")
    print(f"skipped ({len(skipped)}):")
    for s in skipped:
        print(f"  {s['title']}  [{s['reason']}]  {s['url']}")


def load_videos(argv):
    if "--videos" in argv:
        path = argv[argv.index("--videos") + 1]
        VIDEOS.update(json.load(open(path, encoding="utf-8")))


def cmd_run(out_dir, cache_dir):
    plan = json.load(open(os.path.join(cache_dir, "plan.json"), encoding="utf-8"))
    rows = read_csv(out_dir)
    have = {r[6] for r in rows}
    n = max((int(r[0]) for r in rows), default=0)
    excluded = load_excluded(out_dir)
    for s in plan["skipped"]:
        if not s["reason"].startswith("blocked"):
            excluded[s["url"]] = f"{s['title']} - {s['reason']}"
    report = []
    for it in plan["todo"]:
        if it["l"] in have:
            continue
        n += 1
        row, stats = write_article(n, it, cached_page(it["l"], cache_dir), out_dir)
        rows.append(row)
        write_csv(out_dir, rows)  # save after each article so an interruption loses nothing
        report.append({"n": n, "title": it["t"], **stats})
        print(f"{n:03d} imgs={stats['images']} fail={len(stats['failed_images'])} vids={stats['videos']} "
              f"vfail={stats['failed_videos']} pre={stats['pre']} svg={stats['svg']} {row[7]}", flush=True)
    save_excluded(out_dir, excluded)
    write_index(out_dir)
    with open(os.path.join(cache_dir, "report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print(f"done: {len(report)} added, {len(rows)} articles total")


def cmd_redo(out_dir, cache_dir, url):
    rows = read_csv(out_dir)
    row = next(r for r in rows if r[6] == url)
    folder = row[7].split("/", 1)[0]
    dt = datetime.strptime(row[1], "%Y-%m-%d %H:%M").replace(tzinfo=BJ)
    item = {"t": row[2], "l": url, "s": int(dt.timestamp()), "c": int(dt.timestamp())}
    new_row, stats = write_article(int(row[0]), item, cached_page(url, cache_dir), out_dir, folder)
    new_row[1] = row[1]  # keep the recorded timestamp
    rows = [new_row if r[6] == url else r for r in rows]
    write_csv(out_dir, rows)
    write_index(out_dir)
    print(f"{row[0]} regenerated: {stats}")


def main(argv):
    if len(argv) < 2:
        sys.exit(__doc__)
    cmd = argv[1]
    if cmd == "plan":
        cmd_plan(argv[2], argv[3], argv[4])
    elif cmd == "run":
        load_videos(argv)
        cmd_run(argv[2], argv[3])
    elif cmd == "redo":
        load_videos(argv)
        cmd_redo(argv[2], argv[3], argv[4])
    elif cmd == "index":
        write_index(argv[2])
    else:
        sys.exit(__doc__)


main(sys.argv)
