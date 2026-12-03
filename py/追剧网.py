#!/usr/bin/python
# -*- coding: utf-8 -*-
# 追剧网 T4 源  https://www.xywybyby.com/
# CMS: MacCMS（自定义路由 /vodtypeas /voddetailgx /vodplays）
import json
import re
import time
from urllib.parse import urljoin, urlparse, quote
import requests
from base.spider import Spider


class Spider(Spider):
    HOST = "https://www.xywybyby.com"
    # 站点搜索限流：间隔<3秒返回"系统提示"页(mac_msg_jump)，留缓冲取 3.5s
    SEARCH_MIN_INTERVAL = 3.5
    _last_search_ts = 0.0
    CATEGORIES = [
        {"key": "1", "name": "电影"},
        {"key": "2", "name": "电视剧"},
        {"key": "3", "name": "综艺"},
        {"key": "4", "name": "动漫"},
        {"key": "26", "name": "短剧"},
        {"key": "6", "name": "动作片"},
        {"key": "7", "name": "喜剧片"},
        {"key": "8", "name": "爱情片"},
        {"key": "9", "name": "科幻片"},
        {"key": "10", "name": "恐怖片"},
        {"key": "11", "name": "剧情片"},
        {"key": "12", "name": "战争片"},
        {"key": "24", "name": "纪录片"},
        {"key": "20", "name": "美剧"},
        {"key": "13", "name": "韩剧"},
        {"key": "14", "name": "日剧"},
        {"key": "15", "name": "泰剧"},
        {"key": "16", "name": "港剧"},
        {"key": "25", "name": "国产剧"},
    ]

    def getName(self):
        return "追剧网"

    def init(self, extend=""):
        self.host = self.HOST
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Linux; Android 12; Pixel 6) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
            "Referer": self.host + "/",
        }
        try:
            self.session = requests.Session()
            self.session.headers.update(self.headers)
        except Exception:
            self.session = None

    # ---------- 基础请求 ----------
    def _get(self, url):
        try:
            r = self.session.get(url, headers=self.headers, timeout=15, verify=False,
                                 proxies=self.session.proxies or None)
            r.encoding = r.apparent_encoding or "utf-8"
            return r.text
        except Exception:
            return ""

    def _fix(self, url):
        return urljoin(self.host + "/", url or "")

    def _is_media(self, url):
        return urlparse(url).scheme in ("http", "https") and bool(
            re.search(r"\.(?:m3u8|mp4)(?:$|[?#])", urlparse(url).path, re.I))

    def _probe_media(self, url):
        """真直链门禁：实测 m3u8 返回 #EXTM3U / mp4 返回视频特征才放行"""
        if not self._is_media(url):
            return ""
        try:
            r = self.session.get(url, headers={**self.headers, "Range": "bytes=0-4095"},
                                 timeout=15, verify=False, stream=True,
                                 proxies=self.session.proxies or None)
            data = next(r.iter_content(4096), b"")
            ctype = r.headers.get("Content-Type", "").lower()
            final = r.url
            if not r.ok:
                return ""
            if re.search(r"\.m3u8(?:$|[?#])", urlparse(final).path, re.I):
                return final if b"#EXTM3U" in data else ""
            return final if "video/" in ctype or data[4:12].find(b"ftyp") >= 0 else ""
        except Exception:
            return ""

    # ---------- 列表解析 ----------
    @staticmethod
    def _clean(text):
        return re.sub(r"\s+", " ", (text or "").replace("影片信息", "")).strip()

    def _list(self, html):
        """解析 movie-list-body 网格卡片：href / 封图 / 标题"""
        out = []
        seen = set()
        if not html:
            return out
        for m in re.finditer(
                r"<div class=\"movie-list-item\">\s*<a href='([^']+)'>\s*"
                r"<div class=\"movie-post-wrapper\">\s*(<div[^>]*>)", html):
            href, tag = m.group(1), m.group(2)
            vid = re.search(r"/voddetailgx/(\d+)/", href)
            if not vid:
                continue
            vid = vid.group(1)
            if vid in seen:
                continue
            # 标题取同块内的 movie-title
            seg = html[m.end():m.end() + 400]
            tm = re.search(r"<div class=\"movie-title[^\"]*\"[^>]*>([^<]+)</div>", seg)
            seen.add(vid)
            # 首页真图在 data-original（style 是占位图），分类页真图在 style
            pic = ""
            dm = re.search(r'data-original="([^"]*)"', tag)
            sm2 = re.search(r"background-image: url\('([^']*)'\)", tag)
            for cand in ((dm.group(1) if dm else ""), (sm2.group(1) if sm2 else "")):
                if cand and "img-bj-k" not in cand and "template/fox" not in cand:
                    pic = cand
                    break
            out.append({
                "vod_id": vid,
                "vod_name": self._clean(tm.group(1)) if tm else vid,
                "vod_pic": self._fix(pic),
            })
        return out

    def _pagecount(self, html, pg):
        m = re.search(r"class=\"page-number page-next display\"[^>]*title=\"尾页\"[^>]*>",
                      html) or re.search(r"page-next display\" title=\"尾页\"", html)
        nums = [int(x) for x in re.findall(r"/vodtypeas/\d+-(\d+)/", html)]
        if nums:
            return max(nums)
        nxt = "page-next" in html and "display" not in (m.group(0) if m else "")
        return pg + 1 if nxt else pg

    # ---------- 六接口 ----------
    def homeContent(self, filter):
        html = self._get(self.host)
        classes = [{"type_id": c["key"], "type_name": c["name"]} for c in self.CATEGORIES]
        return {"class": classes, "list": self._list(html), "filters": {}}

    def homeVideoContent(self):
        return {"list": self._list(self._get(self.host))}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        if pg > 1:
            url = f"{self.host}/vodtypeas/{tid}-{pg}/"
        else:
            url = f"{self.host}/vodtypeas/{tid}/"
        html = self._get(url)
        items = self._list(html)
        limit = len(items) or 24
        pagecount = self._pagecount(html, pg)
        return {"page": pg, "pagecount": pagecount, "limit": limit, "total": 0, "list": items}

    def detailContent(self, ids):
        out = []
        for vid in ids:
            try:
                v = self._detail_one(str(vid))
                if v:
                    out.append(v)
            except Exception:
                continue
        return {"list": out}

    def _detail_one(self, vid):
        html = self._get(f"{self.host}/voddetailgx/{vid}/")
        if not html:
            return None
        nm = re.search(r"<h1[^>]*title=\"([^\"]+)\"", html)
        name = self._clean(nm.group(1)) if nm else vid
        pic = ""
        pm = re.search(r"<div class=\"poster\">\s*<img src=\"([^\"]+)\"", html)
        if pm:
            pic = self._fix(pm.group(1))
        # 字段提取：og 元数据为准（页面标签"导演/演员"互换，og 数据正确）
        def og(prop):
            m = re.search(r'property="og:video:' + prop + r'" content="([^"]*)"', html)
            return self._clean(m.group(1)) if m else ""
        cls = og("class")
        year = ""
        ym = re.search(r"上映时间：([^<]*)", html)
        if ym:
            year = self._clean(ym.group(1))
        state = ""
        sm = re.search(r"资源类别：([^<]*)", html)
        if sm:
            state = self._clean(sm.group(1))
        if not state:
            state = og("update_new")
        actor = og("actor")
        director = og("director")
        area = og("area")
        lang = og("language")
        # 简介：剧情介绍段（排除站点固定话术）
        content = ""
        cm2 = re.search(r"<p class=\"juqingxiangqing\">.*?</p>\s*<p>(.*?)</p>", html, re.S)
        if cm2:
            text = re.sub(r"<[^>]+>", "", cm2.group(1))
            text = self._clean(text)
            if "收集于网络" not in text:
                content = text
        # 线路：按 playsx box 出现顺序，summary 内含线路名
        groups, order, seen = {}, [], set()
        box_names = {}
        for bm in re.finditer(
                r"<div id=\"playsx\"[^>]*>\s*<div class=\"summary\">([^<]*)</div>(.*?)"
                r"(?=<div id=\"playsx\"|<div class=\"bj br card\">)", html, re.S):
            summary = self._clean(bm.group(1))
            lm = re.search(r"当前资源由(.+?)提供", summary)
            route = self._clean(lm.group(1)) if lm else ""
            seg = bm.group(2)
            eps = re.findall(r"<a class=\"btn\" href=\"(/vodplays/[^\"]+)\">([^<]+)</a>", seg)
            for href, title in eps:
                title = self._clean(title)
                if not title:
                    continue
                sid_m = re.search(r"/vodplays/\d+-(\d+)-\d+/", href)
                if not sid_m:
                    continue
                sid = sid_m.group(1)
                if sid not in groups:
                    groups[sid] = []
                    order.append(sid)
                    if route:
                        box_names[sid] = route
                item = title + "$" + href
                if item not in seen:
                    groups[sid].append(item)
                    seen.add(item)
        if not order:
            return None
        # 线路显示名：优先 summary 内的线路名，否则线路N
        names = []
        for sid in order:
            box_name = box_names.get(sid, "")
            names.append(box_name if box_name else "线路" + sid)
        play_from = names
        play_url = ["#".join(groups[sid]) for sid in order]
        vod = {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "type_name": cls,
            "vod_year": year,
            "vod_area": area,
            "vod_remarks": state,
            "vod_actor": actor,
            "vod_director": director,
            "vod_content": content,
            "vod_play_from": "$$$".join(play_from),
            "vod_play_url": "$$$".join(play_url),
        }
        if lang:
            vod["vod_language"] = lang
        return vod

    def searchContent(self, key, quick, pg="1"):
        pg = int(pg) if str(pg).isdigit() else 1
        # 站点搜索分页格式：/vodsearch/{wd}----------{pg}---/（第10段为页码）
        url = f"{self.host}/vodsearch/{quote(str(key))}----------{pg}---/"
        # 客户端节流：距上次搜索不足站点限流间隔(3s)时主动等待，避免命中"系统提示"页
        cls = type(self)
        try:
            gap = time.time() - cls._last_search_ts
            if gap < self.SEARCH_MIN_INTERVAL:
                time.sleep(self.SEARCH_MIN_INTERVAL - gap)
        except Exception:
            pass
        html = self._get(url)
        # 命中限流页("mac_msg_jump"/"请不要频繁操作")则退避重试一次
        for _ in range(2):
            if html and ("mac_msg_jump" not in html and "请不要频繁操作" not in html):
                break
            time.sleep(self.SEARCH_MIN_INTERVAL)
            html = self._get(url)
        try:
            cls._last_search_ts = time.time()
        except Exception:
            pass
        return {"page": pg, "list": self._search_list(html)}

    def _search_list(self, html):
        """搜索页主体结果：vod-search-list 结构"""
        out = []
        seen = set()
        for m in re.finditer(
                r"<a target=\"_top\" href=\"(/voddetailgx/(\d+)/)\" class=\"cover-link\">\s*"
                r"<div class=\"movie-post-lazyload[^\"]*\" data-original=\"([^\"]*)\"", html):
            href, vid, pic = m.group(1), m.group(2), m.group(3)
            if vid in seen:
                continue
            seg = html[m.end():m.end() + 800]
            tm = re.search(r"<div class=\"movie-title[^\"]*\"[^>]*>([^<]+)</div>", seg)
            meta = re.search(r"<div class=\"meta getop[^\"]*\">([^<]*)</div>", seg)
            item = {
                "vod_id": vid,
                "vod_name": self._clean(tm.group(1)) if tm else vid,
                "vod_pic": self._fix(pic or ""),
            }
            if meta:
                item["vod_remarks"] = self._clean(meta.group(1))
            seen.add(vid)
            out.append(item)
        return out

    def playerContent(self, flag, id, vipFlags):
        play_url = self._fix(id if id.startswith("http") else id)
        body = self._get(play_url)
        url = ""
        m = re.search(r"player_aaaa\s*=\s*(\{.*?\})\s*</script>", body, re.S)
        if m:
            try:
                d = json.loads(m.group(1))
                url = d.get("url", "") or ""
            except Exception:
                url = ""
        if not url:
            m2 = re.search(r"https?://[^\"'<>\s]+\.(?:m3u8|mp4)[^\"'<>\s]*", body, re.I)
            if m2:
                url = m2.group(0).replace("&amp;", "&")
        url = self._fix(url)
        headers = dict(self.headers)
        headers["Referer"] = self.host + "/"
        if self._is_media(url):
            probed = self._probe_media(url)
            if probed:
                return {"parse": 0, "url": probed, "header": json.dumps(headers)}
            return {"parse": 0, "url": url, "header": json.dumps(headers)}
        return {"parse": 1, "url": play_url, "header": json.dumps(headers)}
