#!/usr/bin/python
# -*- coding: utf-8 -*-
# 爱情电影网 T4 源（www.gsgxedu.cn）
# 结构: 分类 /viewstar/{slug}.html(?page=&year=&area=) | 详情 /hdtv/{slug}.html | 播放 /v_film/{slug}-{sid}-{nid}.html
# 播放页 var player_aaaa={"url":"...m3u8",...} encrypt=0 直链
# 反爬要点: 详情页剧集链接必须过滤蜜罐（slug 前缀不匹配详情页 slug 的全是假链接）
# 分页条 cqcyyjy.com 跨域链接与 /sshow/ /vodshow/ 路由为蜜罐，一律忽略

import re
import json
from urllib.parse import urljoin, quote

import requests
from base.spider import Spider


class Spider(Spider):

    def getName(self):
        return "爱情电影网"

    def init(self, extend=""):
        self.name = "爱情电影网"
        self.host = "https://www.gsgxedu.cn"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": self.host + "/",
        }
        # 一级分类 slug 与名称（站内导航顺序）
        self.categories = [
            {"type_id": "dianying", "type_name": "电影"},
            {"type_id": "dianshiju", "type_name": "电视剧"},
            {"type_id": "zongyi", "type_name": "综艺"},
            {"type_id": "dongman", "type_name": "动漫"},
        ]
        # 二级分类（type_id 为 viewstar slug）
        self.sub_categories = [
            {"type_id": "dongzuopian", "type_name": "动作片"},
            {"type_id": "xijupian", "type_name": "喜剧片"},
            {"type_id": "aiqingpian", "type_name": "爱情片"},
            {"type_id": "kehuanpian", "type_name": "科幻片"},
            {"type_id": "kongbupian", "type_name": "恐怖片"},
            {"type_id": "juqingpian", "type_name": "剧情片"},
            {"type_id": "zhanzhengpian", "type_name": "战争片"},
            {"type_id": "jingsongpian", "type_name": "惊悚片"},
            {"type_id": "jiatingpian", "type_name": "家庭片"},
            {"type_id": "guzhuangpian", "type_name": "古装片"},
            {"type_id": "lishipian", "type_name": "历史片"},
            {"type_id": "xuanyipian", "type_name": "悬疑片"},
            {"type_id": "zainanpian", "type_name": "灾难片"},
            {"type_id": "jilupian", "type_name": "记录片"},
            {"type_id": "donghuapian", "type_name": "动画片"},
            {"type_id": "fanzuipian", "type_name": "犯罪片"},
            {"type_id": "guochanju", "type_name": "国产剧"},
            {"type_id": "xianggangju", "type_name": "香港剧"},
            {"type_id": "hanguoju", "type_name": "韩国剧"},
            {"type_id": "oumeiju", "type_name": "欧美剧"},
            {"type_id": "taiwanju", "type_name": "台湾剧"},
            {"type_id": "ribenju", "type_name": "日本剧"},
            {"type_id": "haiwaiju", "type_name": "海外剧"},
            {"type_id": "taiguoju", "type_name": "泰国剧"},
            {"type_id": "duanju", "type_name": "短剧"},
            {"type_id": "daluzongyi", "type_name": "大陆综艺"},
            {"type_id": "gangtaizongyi", "type_name": "港台综艺"},
            {"type_id": "rihanzongyi", "type_name": "日韩综艺"},
            {"type_id": "oumeizongyi", "type_name": "欧美综艺"},
            {"type_id": "guochandongman", "type_name": "国产动漫"},
            {"type_id": "oumeidongman", "type_name": "欧美动漫"},
            {"type_id": "ribendongman", "type_name": "日本动漫"},
        ]
        self.session = requests.Session()
        self.session.headers.update(self.headers)

    # ---------- 基础工具 ----------

    def _get(self, url):
        try:
            r = self.session.get(url, timeout=(10, 25), verify=False,
                                 proxies=self.session.proxies or None)
            r.encoding = "utf-8"
            if not r.ok:
                return ""
            return r.text
        except Exception:
            return ""

    def _fix(self, url):
        return urljoin(self.host + "/", url or "")

    @staticmethod
    def _text(s):
        return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s or "")).replace("&nbsp;", " ").strip()

    def _is_media(self, url):
        return bool(re.search(r"\.(?:m3u8|mp4)(?:$|[?#])", url, re.I))

    def _probe_media(self, url):
        if not self._is_media(url):
            return ""
        try:
            r = self.session.get(url, headers={**self.headers, "Range": "bytes=0-4095"},
                                 timeout=(8, 15), verify=False, stream=True,
                                 proxies=self.session.proxies or None)
            data = next(r.iter_content(4096), b"")
            ctype = r.headers.get("Content-Type", "").lower()
            final = r.url
            if not r.ok:
                return ""
            if re.search(r"\.m3u8(?:$|[?#])", final, re.I):
                return final if b"#EXTM3U" in data else ""
            return final if "video/" in ctype or b"ftyp" in data[4:12] else ""
        except Exception:
            return ""

    # ---------- 列表解析（分类页/搜索页/首页通用） ----------

    def _list(self, html):
        """解析列表卡片。
        分类页/首页: <a class="...video-img lazyload" href="/hdtv/slug.html" data-original="...">
        搜索页: <a class="...block-fea lazyload" data-original="..." href="/hdtv/slug.html" title="名">
        """
        if not html:
            return []
        out, seen = [], set()
        # 搜索页卡片: block-fea 带 title
        for m in re.finditer(
                r'<a[^>]*class="[^"]*block-fea[^"]*lazyload[^"]*"[^>]*href="(/hdtv/[^"/]+)\.html"[^>]*title="([^"]*)"[^>]*data-original="([^"]*)"'
                r'|<a[^>]*class="[^"]*block-fea[^"]*lazyload[^"]*"[^>]*data-original="([^"]*)"[^>]*href="(/hdtv/[^"/]+)\.html"[^>]*title="([^"]*)"',
                html):
            if m.group(1):
                href, title, pic = m.group(1), m.group(2), m.group(3)
            else:
                pic, href, title = m.group(4), m.group(5), m.group(6)
            slug = href.rsplit("/", 1)[-1]
            if not slug or slug in seen:
                continue
            seen.add(slug)
            out.append({
                "vod_id": slug,
                "vod_name": title or slug,
                "vod_pic": self._fix(pic),
                "vod_remarks": "",
            })
        if out:
            return out
        # 分类页/首页卡片: video-img（title 在兄弟锚点 video-name 上）
        blocks = re.findall(
            r'<a[^>]*class="[^"]*video-img[^"]*"[^>]*href="(/hdtv/[^"/]+)\.html"[^>]*data-original="([^"]*)"',
            html, re.S)
        for href, pic in blocks:
            slug = href.rsplit("/", 1)[-1]
            if not slug or slug in seen:
                continue
            seen.add(slug)
            m = re.search(
                r'href="' + re.escape(href) + r'\.html"[^>]*title="([^"]+)"', html)
            name = m.group(1) if m else slug
            out.append({
                "vod_id": slug,
                "vod_name": name,
                "vod_pic": self._fix(pic),
                "vod_remarks": "",
            })
        return out

    # ---------- 首页 ----------

    def homeContent(self, filter):
        result = {"class": self.categories + self.sub_categories, "list": [], "filters": {}}
        html = self._get(self.host + "/")
        result["list"] = self._list(html)
        return result

    def homeVideoContent(self):
        return {"list": self._list(self._get(self.host + "/"))}

    # ---------- 分类 ----------

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        url = "%s/viewstar/%s.html" % (self.host, tid)
        params = []
        if extend:
            year = extend.get("year", "")
            area = extend.get("area", "")
            if year and year != "全部":
                params.append("year=" + quote(str(year)))
            if area and area != "全部":
                params.append("area=" + quote(str(area)))
        if pg > 1:
            params.append("page=%d" % pg)
        if params:
            url += "?" + "&".join(params)
        html = self._get(url)
        items = self._list(html)
        # pagecount: 解析站内分页数字（蜜罐域名仅取数字，不跟随链接）
        pagecount = pg
        m = re.search(r'title="(\d+)">[^<]*</a>\s*<a[^>]*class="[^"]*page-last"', html)
        if m:
            pagecount = max(int(m.group(1)), pg)
        else:
            m2 = re.findall(r'title="(\d+)"', html)
            nums = [int(x) for x in m2 if x.isdigit()]
            if nums:
                pagecount = max(max(nums), pg)
        return {
            "page": pg,
            "pagecount": pagecount,
            "limit": len(items) or 20,
            "total": 0,
            "list": items,
        }

    # ---------- 详情 ----------

    def detailContent(self, ids):
        out = []
        for vid in ids:
            try:
                slug = str(vid)
                html = self._get("%s/hdtv/%s.html" % (self.host, slug))
                if not html:
                    continue
                body = re.sub(r"<script.*?</script>", "", html, flags=re.S)
                body = re.sub(r"<style.*?</style>", "", body, flags=re.S)

                # 名称/封面
                m = re.search(r'<h1[^>]*>\s*<a[^>]*>([^<]+)</a>', body)
                name = self._text(m.group(1)) if m else slug
                m = re.search(r'class="[^"]*block-fea[^"]*"[^>]*data-original="([^"]+)"', body)
                pic = self._fix(m.group(1)) if m else ""

                # 信息字段
                year = ""
                area = ""
                m = re.search(r"<span>年份：</span>([^<]+)<", body)
                if m:
                    year = self._text(m.group(1))
                m = re.search(r"<span>地区：</span>([^<]+)<", body)
                if m:
                    area = self._text(m.group(1))
                m = re.search(r"<span>类型：</span>([^<]+)<", body)
                typ = self._text(m.group(1)) if m else ""
                # 剧情
                m = re.search(r"<span>剧情：</span>(.{0,300})", body, re.S)
                desc = self._text(m.group(1))[:120] if m else ""

                # 播放线路: tab 顺序 + 对应 ul#ewave-playlist-N
                tabs = re.findall(
                    r'data-target="#ewave-playlist-(\d+)"[^>]*>\s*<a[^>]*>([^<]+)</a>', body)
                froms, urls = [], []
                for pid, line_name in tabs:
                    line_name = self._text(line_name) or ("线路%s" % pid)
                    if line_name in ("选择播放源", "播放线路", "展开", "收起"):
                        continue
                    m2 = re.search(
                        r'<ul[^>]*id="ewave-playlist-' + pid + r'"[^>]*>(.*?)</ul>', body, re.S)
                    if not m2:
                        continue
                    eps = re.findall(
                        r'href="(/v_film/([^"/]+?)-(\d+)-(\d+)\.html)"[^>]*>([^<]+)<', m2.group(1))
                    links = []
                    seen_ep = set()
                    for href, ep_slug, sid, nid, ep_name in eps:
                        ep_name = self._text(ep_name)
                        # 蜜罐防御: 播放链接 slug 前缀必须等于详情页 slug
                        if ep_slug != slug:
                            continue
                        if not ep_name or ep_name in ("立即播放", "选择播放源"):
                            continue
                        key = (sid, nid)
                        if key in seen_ep:
                            continue
                        seen_ep.add(key)
                        links.append("%s$%s" % (ep_name, href))
                    if links:
                        froms.append(line_name)
                        urls.append("#".join(links))

                if not froms:
                    continue
                out.append({
                    "vod_id": slug,
                    "vod_name": name,
                    "vod_pic": pic,
                    "type_name": typ,
                    "vod_year": year,
                    "vod_area": area,
                    "vod_content": desc,
                    "vod_play_from": "$$$".join(froms),
                    "vod_play_url": "$$$".join(urls),
                })
            except Exception:
                continue
        return {"list": out}

    # ---------- 搜索 ----------

    def searchContent(self, key, quick, pg="1"):
        try:
            url = "%s/tvsearch?wd=%s" % (self.host, quote(str(key)))
            html = self._get(url)
            items = self._list(html)
            return {"list": items, "page": 1}
        except Exception:
            return {"list": [], "page": 1}

    # ---------- 播放 ----------

    def playerContent(self, flag, id, vipFlags):
        url = self._fix(str(id))
        body = self._get(url)
        m = re.search(r'var player_aaaa\s*=\s*(\{.*?\})\s*</script>', body, re.S)
        media = ""
        if m:
            try:
                d = json.loads(m.group(1))
                media = self._fix(d.get("url", "") or "")
            except Exception:
                media = ""
        if not media:
            # 兜底：直接在页面里找 m3u8
            c = re.findall(r'https?://[^"\'<>\s]+\.m3u8[^"\'<>\s]*', body)
            if c:
                media = c[0]
        result = {
            "parse": 0 if self._is_media(media) else 1,
            "url": media or url,
            "header": json.dumps({
                "User-Agent": self.headers["User-Agent"],
                "Referer": self.host + "/",
            }),
        }
        return result