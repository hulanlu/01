#!/usr/bin/python
# -*- coding: utf-8 -*-
# 影视大全 (bzdqzdh.com) T4 源
# MacCMS 内核 + conch 模板（自定义路由）
# 分类 /sort/{sid}.html  分页 /sort/{sid}-{N}.html
# 详情 /video/{id}.html  播放 /play/{id}-{sid}-{nid}.html（player_data JSON，encrypt:0 明文 m3u8）
# 搜索 /search/----{N}.html?wd={kw}
import json
import re
import time
from urllib.parse import quote, urljoin
import requests
import urllib3
urllib3.disable_warnings()
from base.spider import Spider

HOST = "https://www.bzdqzdh.com"
UA = ("Mozilla/5.0 (Linux; Android 12; Pixel 6) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")

# 可分页的子分类（type_id 用数字 sid，客户端切分类最稳）
# 电影子类 / 剧集子类 / 动漫 / 综艺
CATEGORIES = [
    {"type_id": "932", "type_name": "动作"},
    {"type_id": "98", "type_name": "喜剧"},
    {"type_id": "912", "type_name": "剧情"},
    {"type_id": "910", "type_name": "恐怖"},
    {"type_id": "96", "type_name": "科幻"},
    {"type_id": "939", "type_name": "爽剧"},
    {"type_id": "913", "type_name": "国产剧"},
    {"type_id": "916", "type_name": "欧美剧"},
    {"type_id": "915", "type_name": "港剧"},
    {"type_id": "934", "type_name": "日剧"},
    {"type_id": "920", "type_name": "国产剧2"},
    {"type_id": "921", "type_name": "日剧2"},
    {"type_id": "922", "type_name": "欧美剧2"},
    {"type_id": "923", "type_name": "海外剧"},
    {"type_id": "94", "type_name": "动漫"},
    {"type_id": "93", "type_name": "综艺"},
]

# 4 个大类聚合页（供首页预览面板，不可分页）
AGG_BIG = ["91", "92", "94", "93"]


class Spider(Spider):
    # ---------- 基础 ----------
    def getName(self):
        return "影视大全"

    def init(self, extend=""):
        self.name = "影视大全"
        self.host = HOST
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": UA,
            "Referer": HOST + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
        })
        self._name_by_sid = {c["type_id"]: c["type_name"] for c in CATEGORIES}
        try:
            if extend:
                d = json.loads(extend)
                if d.get("host"):
                    self.host = d["host"]
        except Exception:
            pass

    # ---------- 工具 ----------
    def _get(self, path, data=None, referrer=None):
        url = urljoin(self.host + "/", path if path.startswith("http") else path)
        try:
            hdrs = {}
            if referrer:
                hdrs["Referer"] = referrer
            if data is None:
                r = self.session.get(url, headers=hdrs or None, timeout=20, verify=False,
                                     proxies=self.session.proxies or None)
            else:
                r = self.session.post(url, data=data, headers=hdrs or None, timeout=20,
                                      verify=False, proxies=self.session.proxies or None)
            r.encoding = "utf-8"
            return r.text or ""
        except Exception:
            return ""

    def _list_block(self, html, li_class=""):
        """提取列表容器内条目（分类页/搜索页共用）。li_class 限定条目 class（如 searchlist_item）。"""
        out = []
        seen = set()
        # 逐块扫所有 <ul class="vodlist ...">，取含目标 li 的块
        for m in re.finditer(r'<ul class="vodlist[^"]*">(.*?)</ul>', html, re.S):
            seg = m.group(1)
            for it in re.finditer(
                    r'<a class="vodlist_thumb[^"]*" href="(/video/\d+\.html)" title="([^"]*)"'
                    r'[^>]*data-original="([^"]*)"[^>]*>', seg, re.S):
                href, name, pic = it.groups()
                # 限定 li 类型（可选）
                if li_class:
                    lseg = seg[:it.start()]
                    lm = re.search(r'<li class="([^"]*%s[^"]*)"' % re.escape(li_class), lseg[-600:])
                    if not lm:
                        continue
                key = href
                if key in seen:
                    continue
                seen.add(key)
                remark = ""
                block = seg[it.start():it.start() + 1200]
                rm = re.search(r'<span class="[^"]*xszxj[^"]*"[^>]*>([^<]*)</span>', block)
                if not rm:
                    rm = re.search(r'pic_text[^>]*>([^<]+)</span>', block)
                if rm:
                    remark = rm.group(1).strip()
                out.append({
                    "vod_id": urljoin(self.host + "/", href),
                    "vod_name": name.strip(),
                    "vod_pic": pic.strip(),
                    "vod_remark": remark,
                })
        return out

    def _media_probe(self, src):
        """Range 探测 m3u8/mp4，确认是否真直链。"""
        try:
            r = self.session.get(src, headers={"Range": "bytes=0-4095", "Referer": self.host},
                                 timeout=20, verify=False,
                                 proxies=self.session.proxies or None)
            head = r.content[:4096]
            txt = head.decode("utf-8", "ignore")
            if r.status_code in (200, 206) and (
                    "#EXTM3U" in txt or "video/" in (r.headers.get("Content-Type") or "")
                    or b"ftyp" in head):
                return True
        except Exception:
            pass
        return False

    # ---------- 接口 ----------
    def homeContent(self, filter):
        html = self._get("/")
        items = []
        seen = set()
        # 大类聚合页各自面板：直接扫全文所有 vodlist 块（每个面板 10 条左右），做首页预览
        for m in re.finditer(r'<ul class="vodlist[^"]*">(.*?)</ul>', html, re.S):
            seg = m.group(1)
            for it in re.finditer(
                    r'<a class="vodlist_thumb[^"]*" href="(/video/\d+\.html)" title="([^"]*)"'
                    r'[^>]*data-original="([^"]*)"[^>]*>', seg, re.S):
                href, name, pic = it.groups()
                if href in seen:
                    continue
                seen.add(href)
                items.append({
                    "vod_id": urljoin(self.host + "/", href),
                    "vod_name": name.strip(),
                    "vod_pic": pic.strip(),
                    "vod_remark": "",
                })
            if len(items) >= 30:
                break
        return {"class": CATEGORIES, "list": items, "filters": {}}

    def homeVideoContent(self):
        return {"list": self.homeContent({})["list"]}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if str(pg).isdigit() else 1
        # tid 可能是：数字 sid / 中文名 / JSON 串 / 带路径 —— 统一解析成 sid
        key = str(tid or "").strip()
        if key.startswith("{") or key.startswith("["):
            try:
                d = json.loads(key)
                if isinstance(d, dict):
                    key = str(d.get("type_id") or d.get("key") or d.get("sid") or d.get("type_name") or "")
            except Exception:
                pass
        cands = key.strip('"/').split("/")
        resolved = ""
        if cands and cands[-1].isdigit() and cands[-1] in self._name_by_sid:
            resolved = cands[-1]
        elif key.isdigit() and key in self._name_by_sid:
            resolved = key
        else:
            for c in CATEGORIES:
                if key == c["type_name"] or key.endswith(c["type_name"]) or c["type_name"] in key:
                    resolved = c["type_id"]
                    break
        if not resolved:
            # 兜底：未知分类返回空（不污染首页）
            self._get("/")
            return {"page": page, "pagecount": page, "limit": 0, "total": 0, "list": []}
        path = "/sort/%s-%d.html" % (resolved, page) if page > 1 else "/sort/%s.html" % resolved
        html = self._get(path, referrer=self.host + "/")
        items = self._list_block(html)
        # 从分页区解析总页数（"最后页"/"尾页" 链接的页码）
        pagecount = page
        m = re.search(r'/sort/%s-(\d+)\.html[^>]*>(?:最后页|尾页|末页|>)' % resolved, html)
        if m:
            pagecount = int(m.group(1))
        else:
            m2 = re.findall(r'/sort/%s-(\d+)\.html' % resolved, html)
            if m2:
                pagecount = int(max(int(x) for x in m2))
        return {"page": page, "pagecount": pagecount, "limit": len(items),
                "total": pagecount * 10, "list": items}

    def detailContent(self, ids):
        out = []
        for vid in ids if isinstance(ids, list) else [ids]:
            try:
                m = re.search(r"(\d+)", str(vid))
                if not m:
                    continue
                vod_id = m.group(1)
                html = self._get("/video/%s.html" % vod_id, referrer=self.host + "/")
                if not html:
                    continue
                title = ""
                tm = re.search(r'<h1[^>]*>(.*?)</h1>', html, re.S)
                if tm:
                    title = re.sub(r"\s+", " ", tm.group(1)).strip()
                pic = ""
                pm = re.search(r'data-original="(https?://[^"]+)"', html)
                if pm:
                    pic = pm.group(1)
                # 信息区（地区/类型/上映时间/导演/主演）
                info = {}
                for label, kk in (("地区", "area"), ("类型", "type"),
                                  ("上映时间", "year"), ("导演", "director"), ("主演", "actor")):
                    mm = re.search(label + r"：</span>\s*([^<\s][^<]*?)(?:<span|</li>|\s*$)", html)
                    if mm:
                        info[kk] = mm.group(1).strip()
                desc = ""
                dm = re.search(r'<h2>剧情介绍</h2>\s*<div class="content_desc[^"]*"[^>]*>(.*?)</div>',
                               html, re.S)
                if dm:
                    desc = re.sub(r"<[^>]+>", "", dm.group(1)).strip()
                # 线路：从详情页 /play/{id}-{sid}-N.html 链接枚举 sid
                sids = []
                for sm in re.finditer(r'/play/%s-(\d+)-\d+\.html' % vod_id, html):
                    s = sm.group(1)
                    if s not in sids:
                        sids.append(s)
                if not sids:
                    sids = ["1"]
                fs, us = [], []
                # 取第一个 sid 的播放页拿全量集数（该站通常单线路）
                try:
                    sid0 = sids[0]
                    play_html = self._get("/play/%s-%s-1.html" % (vod_id, sid0),
                                          referrer=self.host + "/video/%s.html" % vod_id)
                    # 集数列表：playlist_full（全量）优先，回退 content_playlist
                    eps = []
                    pf = re.search(r'<div class="playlist_full"[^>]*>(.*?)</div></div>',
                                   play_html, re.S)
                    if not pf:
                        pf = re.search(r'<div class="playlist_full"[^>]*>(.*?)<div', play_html, re.S)
                    pseg = pf.group(1) if pf else ""
                    if not pseg:
                        cm = re.search(r'<ul class="content_playlist[^"]*">(.*?)</ul>', play_html, re.S)
                        pseg = cm.group(1) if cm else ""
                    for em in re.finditer(r'href="(/play/%s-\d+-\d+\.html)"[^>]*>([^<]*)</a>' % vod_id,
                                          pseg):
                        eps.append("%s$%s" % (em.group(2).strip() or "第1集",
                                              urljoin(self.host + "/", em.group(1))))
                    if eps:
                        fs.append("在线播放")
                        us.append("#".join(eps))
                except Exception:
                    pass
                out.append({
                    "vod_id": vod_id,
                    "vod_name": title,
                    "vod_pic": pic,
                    "vod_actor": info.get("actor", ""),
                    "vod_director": info.get("director", ""),
                    "vod_area": info.get("area", ""),
                    "vod_year": info.get("year", ""),
                    "vod_type": info.get("type", ""),
                    "vod_content": desc,
                    "vod_play_from": "$$$".join(fs),
                    "vod_play_url": "$$$".join(us),
                })
            except Exception:
                continue
        return {"list": out}

    def searchContent(self, key, quick, pg="1"):
        page = int(pg) if str(pg).isdigit() else 1
        # 搜索路由：/search/----{N}.html?wd={kw}（第1页 N 不写即 ----）
        dash = "-" * (4 if page == 1 else 4)
        url = "/search/%s%d.html?wd=%s" % ("-" * 4, page, quote(str(key)))
        html = self._get(url, referrer=self.host + "/")
        items = self._list_block(html, li_class="searchlist_item")
        if not items:
            # 回退：不限 li 类型再扫一次
            items = self._list_block(html)
        # 搜索分页：找 /search/----{N} 或 下一页
        pagecount = page
        m = re.findall(r'/search/-{4}(\d+)\.html', html)
        if m:
            pagecount = int(max(int(x) for x in m))
        return {"page": page, "pagecount": pagecount, "limit": len(items),
                "total": pagecount * 10, "list": items}

    def playerContent(self, flag, id, vipFlags):
        # id 形如播放页 URL /play/{id}-{sid}-{nid}.html
        html = self._get(id if id.startswith("http") else id, referrer=self.host + "/")
        src = ""
        m = re.search(r'player_data\s*=\s*\{.*?"url"\s*:\s*"([^"]+)"', html, re.S)
        if m:
            src = m.group(1).replace("\\/", "/")
        if not src:
            m2 = re.search(r'(https?://[^"\'<>\s]+\.m3u8)', html)
            if m2:
                src = m2.group(1)
        src = urljoin(self.host + "/", src) if src and not src.startswith("http") else src
        parse = 0 if self._media_probe(src) else 1
        return {"parse": parse, "url": src, "header": json.dumps(
            {"User-Agent": UA, "Referer": self.host + "/"})}