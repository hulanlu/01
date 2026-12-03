#!/usr/bin/python
# 电影先生 silidm.com — MacCMS 模板，播放页 player_aaaa 含 m3u8 直链
import json
import re
from urllib.parse import urljoin, quote
import requests
from lxml import etree
from base.spider import Spider


class Spider(Spider):
    def getName(self):
        return "电影先生"

    def init(self, extend=""):
        self.name = "电影先生"
        self.host = "https://silidm.com"
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
            "Referer": self.host + "/",
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        # 分类 tid 与 slug 映射（/type/{slug}.html）
        self.categories = [
            {"type_id": "dy", "type_name": "电影"},
            {"type_id": "juji", "type_name": "剧集"},
            {"type_id": "dongman", "type_name": "动漫"},
            {"type_id": "zongyi", "type_name": "综艺"},
        ]

    def _get(self, url):
        try:
            r = self.session.get(url, headers=self.headers, timeout=15, verify=False)
            r.encoding = r.apparent_encoding or "utf-8"
            return r.text
        except Exception:
            return ""

    def _fix(self, url):
        return urljoin(self.host + "/", url or "")

    def _is_media(self, url):
        return re.search(r"\.(?:m3u8|mp4)(?:$|[?#])", url or "", re.I) is not None

    def _parse_player(self, html):
        # player_aaaa = {...} 含 url / from
        m = re.search(r"player_aaaa\s*=\s*(\{.*?\})\s*<", html, re.S)
        if not m:
            m = re.search(r"player_aaaa\s*=\s*(\{.*?\})", html, re.S)
        if m:
            try:
                data = json.loads(m.group(1))
                url = data.get("url", "")
                if url:
                    return url, data.get("from", "")
            except Exception:
                pass
        # 兜底：正文首个 m3u8
        c = re.search(r'https?://[^"\'<>\s]+\.m3u8[^"\'<>\s]*', html, re.I)
        return (c.group(0).replace("\\/", "/"), "") if c else ("", "")

    def _list(self, html):
        if not html:
            return []
        tree = etree.HTML(html)
        if tree is None:
            return []
        out, seen = [], set()
        # 分类/首页：module-item-pic > a[href=/video/{id}.html]
        items = tree.xpath('//div[contains(@class,"module-item-pic")]//a[contains(@href,"/video/")]')
        # 搜索页：module-search-item h3 > a[href=/video/{id}.html]
        items += tree.xpath('//div[contains(@class,"module-search-item")]//h3//a[contains(@href,"/video/")]')
        for a in items:
            try:
                href = a.get("href", "")
                m = re.search(r"/video/(\d+)\.html", href)
                if not m or m.group(1) in seen:
                    continue
                seen.add(m.group(1))
                vid = m.group(1)
                name = a.get("title") or "".join(a.xpath(".//text()")).strip()
                if not name:
                    continue
                img = a.xpath(".//img")
                pic = ""
                if img:
                    pic = self._fix(img[0].get("data-src") or img[0].get("data-original") or img[0].get("src") or "")
                out.append({"vod_id": vid, "vod_name": name, "vod_pic": pic})
            except Exception:
                continue
        return out

    def homeContent(self, filter):
        return {"class": self.categories, "list": self._list(self._get(self.host)), "filters": {}}

    def homeVideoContent(self):
        return {"list": self._list(self._get(self.host))}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        html = self._get(f"{self.host}/type/{tid}-{pg}.html")
        items = self._list(html)
        return {"page": pg, "pagecount": pg if items else pg - 1, "limit": len(items) or 20, "total": 0, "list": items}

    def detailContent(self, ids):
        out = []
        for vid in ids:
            try:
                html = self._get(f"{self.host}/video/{vid}.html")
                if not html:
                    continue
                tree = etree.HTML(html)
                if tree is None:
                    continue
                h1 = tree.xpath("//h1[contains(@class,'page-title')]")
                name = "".join(h1[0].xpath(".//text()")).strip() if h1 else str(vid)
                pic = ""
                p = tree.xpath('//div[contains(@class,"module-item-pic")]//img')
                if p:
                    pic = self._fix(p[0].get("data-src") or p[0].get("src") or "")
                # 每条线路一个 #source-{from} 容器，tab data-source 给线路名
                sources, urls = [], []
                tabs = tree.xpath('//div[contains(@class,"play-source-tab")]')
                tab_map = {t.get("data-source"): "".join(t.xpath(".//text()")).strip() for t in tabs}
                panels = tree.xpath('//div[starts-with(@id,"source-")]')
                for panel in panels:
                    key = panel.get("id", "").replace("source-", "")
                    sname = tab_map.get(key, key or f"线路{len(sources)+1}")
                    eps = []
                    for a in panel.xpath('.//a[contains(@href,"/play/")]'):
                        ehref = a.get("href", "")
                        em = re.search(r"/play/(\d+-\d+-\d+)\.html", ehref)
                        if not em:
                            continue
                        etext = " ".join("".join(a.xpath(".//text()")).split()) or f"第{em.group(1).split('-')[-1]}集"
                        eps.append(etext + "$" + f"{self.host}/play/{em.group(1)}.html")
                    if eps:
                        sources.append(sname)
                        urls.append("#".join(eps))
                out.append({
                    "vod_id": str(vid), "vod_name": name, "vod_pic": pic,
                    "vod_play_from": "$$$".join(sources), "vod_play_url": "$$$".join(urls),
                })
            except Exception:
                continue
        return {"list": out}

    def searchContent(self, key, quick, pg="1"):
        pg = int(pg) if str(pg).isdigit() else 1
        if pg > 1:
            return {"list": [], "page": pg}
        try:
            url = f"{self.host}/search/{quote(key)}-------------.html"
            return {"list": self._list(self._get(url)), "page": 1}
        except Exception:
            return {"list": [], "page": 1}

    def playerContent(self, flag, id, vipFlags):
        html = self._get(id)
        url, _from = self._parse_player(html)
        if url and self._is_media(url):
            return {"parse": 0, "url": url, "header": json.dumps(self.headers)}
        return {"parse": 0, "url": url or id, "header": json.dumps(self.headers)}
