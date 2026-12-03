#!/usr/bin/python
# -*- coding: utf-8 -*-
# 第七影院 (czsmjk.com) T4 源
# MacCMS 内核 + stui 数字模板（自定义路由）
# 分类 /iju/{拼音}/  详情 /dqyd/{id}/  播放 /play/{id}-{sid}-{nid}/
# 分页 = POST 表单 page=N；线路剧集 = AJAX /play-eps/{id}-{sid}/；播放地址 = 内联 var videoSrc
import json
import re
import time
from urllib.parse import quote, urljoin
import requests
import urllib3
urllib3.disable_warnings()
from base.spider import Spider

HOST = "https://www.czsmjk.com"
UA = ("Mozilla/5.0 (Linux; Android 12; Pixel 6) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")

# 28 个可分页子分类（电影/电视剧/动漫/综艺为聚合页，其子分类见各组）
CATEGORIES = [
    {"type_id": "dongzuopian", "type_name": "动作片"},
    {"type_id": "xijupian", "type_name": "喜剧片"},
    {"type_id": "aiqingpian", "type_name": "爱情片"},
    {"type_id": "lunlipian", "type_name": "伦理片"},
    {"type_id": "kehuanpian", "type_name": "科幻片"},
    {"type_id": "kongbupian", "type_name": "恐怖片"},
    {"type_id": "juqingpian", "type_name": "剧情片"},
    {"type_id": "zhanzhengpian", "type_name": "战争片"},
    {"type_id": "fanzuipian", "type_name": "犯罪片"},
    {"type_id": "guzhuangpian", "type_name": "古装片"},
    {"type_id": "guochanju", "type_name": "国产剧"},
    {"type_id": "duanju", "type_name": "短剧"},
    {"type_id": "hanguoju", "type_name": "韩剧"},
    {"type_id": "oumeiju", "type_name": "欧美剧"},
    {"type_id": "ribenju", "type_name": "日剧"},
    {"type_id": "xianggangju", "type_name": "港剧"},
    {"type_id": "taiguoju", "type_name": "泰剧"},
    {"type_id": "taiwanju", "type_name": "台剧"},
    {"type_id": "guochandongman", "type_name": "国产动漫"},
    {"type_id": "rimanhanman", "type_name": "日韩动漫"},
    {"type_id": "dongmandianying", "type_name": "动漫电影"},
    {"type_id": "oumeidongman", "type_name": "欧美动漫"},
    {"type_id": "jingdiandonghua", "type_name": "经典动画"},
    {"type_id": "daluzongyi", "type_name": "大陆综艺"},
    {"type_id": "gangtaizongyi", "type_name": "港台综艺"},
    {"type_id": "rihanzongyi", "type_name": "日韩综艺"},
    {"type_id": "oumeizongyi", "type_name": "欧美综艺"},
    {"type_id": "jilupian", "type_name": "纪录片"},
]


class Spider(Spider):
    # ---------- 基础 ----------
    def getName(self):
        return "第七影院"

    def init(self, extend=""):
        self.name = "第七影院"
        self.host = HOST
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": UA,
            "Referer": HOST + "/",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9",
        })
        self._cat_name = {c["type_id"]: c["type_name"] for c in CATEGORIES}
        try:
            if extend:
                d = json.loads(extend)
                if d.get("host"):
                    self.host = d["host"]
        except Exception:
            pass

    # ---------- 工具 ----------
    def _get(self, path, data=None):
        url = urljoin(self.host + "/", path if path.startswith("http") else path)
        try:
            if data is None:
                r = self.session.get(url, timeout=20, verify=False,
                                     proxies=self.session.proxies or None)
            else:
                r = self.session.post(url, data=data, timeout=20, verify=False,
                                      proxies=self.session.proxies or None)
            r.encoding = "utf-8"
            return r.text or ""
        except Exception:
            return ""

    def _list_block(self, html):
        """提取第一个主列表 <ul class='stui-vodlist clearfix'> 内条目。"""
        out = []
        seen = set()
        m = re.search(r'<ul class="stui-vodlist clearfix">(.*?)</ul>', html, re.S)
        seg = m.group(1) if m else html
        for it in re.finditer(
                r'<a class="stui-vodlist__thumb[^"]*" href="(/dqyd/\d+/)" title="([^"]*)"'
                r'[^>]*data-original="([^"]*)"[^>]*>(.*?)</a>',
                seg, re.S):
            href, name, pic, inner = it.groups()
            key = href
            if key in seen:
                continue
            seen.add(key)
            remark = ""
            rm = re.search(r'pic-text text-right">([^<]*)</span>', inner)
            if rm:
                remark = rm.group(1).strip()
            actor = ""
            am = re.search(
                r'stui-vodlist__detail">.*?<p class="text[^"]*"[^>]*>([^<]*)</p>',
                seg[it.start():it.start() + 800], re.S)
            if am:
                actor = am.group(1).strip()
            out.append({
                "vod_id": urljoin(self.host + "/", href),
                "vod_name": name.strip(),
                "vod_pic": urljoin(self.host + "/", pic),
                "vod_remark": remark,
                "vod_actor": actor,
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
        # 首页各"最新"面板做预览，逐块提取主列表，关联该块前最近的"更多"分类
        html = self._get("/")
        items = []
        seen = set()
        # 先定位每个主列表 ul 及其前面最近的"更多"key
        uls = [m2 for m2 in re.finditer(r'<ul class="stui-vodlist clearfix">', html)]
        mores = {m3.start(): m3.group(1).strip("/") for m3 in
                 re.finditer(r'<a[^>]*href="(/iju/[a-z]+/)"[^>]*>\s*更多', html)}
        for m2 in uls:
            seg = html[m2.end():html.find('</ul>', m2.end())]
            # 该块前 1500 字内最近的"更多"
            cands = [p for p in mores if p < m2.start() and m2.start() - p <= 1500]
            key = mores[max(cands)] if cands else ""
            for it in re.finditer(
                    r'<a class="stui-vodlist__thumb[^"]*" href="(/dqyd/\d+/)" title="([^"]*)"'
                    r'[^>]*data-original="([^"]*)"[^>]*>', seg, re.S):
                href, name, pic = it.groups()
                if href in seen:
                    continue
                seen.add(href)
                items.append({
                    "vod_id": urljoin(self.host + "/", href),
                    "vod_name": name.strip(),
                    "vod_pic": urljoin(self.host + "/", pic),
                    "vod_remark": "",
                    "vod_class": self._cat_name.get(key, ""),
                })
                if len(items) >= 30:
                    break
            if len(items) >= 30:
                break
        return {"class": CATEGORIES, "list": items, "filters": {}}

    def homeVideoContent(self):
        return {"list": self.homeContent({})["list"]}

    def categoryContent(self, tid, pg, filter, extend):
        page = int(pg) if str(pg).isdigit() else 1
        # tid 可能是：拼音 key / 中文名 / JSON串 / dict —— 统一解析成拼音 key
        key = str(tid or "").strip()
        if key.startswith("{") or key.startswith("["):
            try:
                d = json.loads(key)
                if isinstance(d, dict):
                    key = str(d.get("type_id") or d.get("key") or d.get("tid") or d.get("type_name") or "")
            except Exception:
                pass
        cands = key.strip('"/').split("/")
        resolved = ""
        if cands and cands[-1] in self._cat_name:
            resolved = cands[-1]
        else:
            # 中文名（或任意名）→ 拼音 key 反查
            for c in CATEGORIES:
                if key == c["type_name"] or key.endswith(c["type_name"]) or c["type_name"] in key:
                    resolved = c["type_id"]
                    break
        if not resolved:
            # 兜底：未知分类返回首页（站点 301 行为），不报错误条目
            self._get("/")
            return {"page": page, "pagecount": page, "limit": 0, "total": 0, "list": []}
        path = "/iju/%s/" % resolved
        if page == 1:
            html = self._get(path)
        else:
            # 分页用 POST 表单（站点 catPageForm：hidden name=page）
            html = self._get(path, data={"page": str(page)})
        items = self._list_block(html)
        # 从分页区解析总页数（catOpenPicker(this, cur, total)）
        pagecount = page
        m = re.search(r"catOpenPicker\(this,\s*\d+\s*,\s*(\d+)", html)
        if m:
            pagecount = int(m.group(1))
        return {"page": page, "pagecount": pagecount, "limit": len(items),
                "total": pagecount * 36, "list": items}

    def detailContent(self, ids):
        out = []
        for vid in ids if isinstance(ids, list) else [ids]:
            try:
                m = re.search(r"(\d+)", str(vid))
                if not m:
                    continue
                vod_id = m.group(1)
                html = self._get("/dqyd/%s/" % vod_id)
                if not html:
                    continue
                title = ""
                tm = re.search(r'<h1 class="title">([^<]*)</h1>', html)
                if tm:
                    title = tm.group(1).strip()
                pic = ""
                pm = re.search(r'data-original="(/dqyd/\d+\.jpg)"', html)
                if pm:
                    pic = urljoin(self.host + "/", pm.group(1))
                # 基础信息（类型/地区/年份/主演/导演/简介）
                info = {}
                for label, key in (("类型", "type"), ("地区", "area"),
                                   ("年份", "year"), ("主演", "actor"), ("导演", "director")):
                    mm = re.search(label + r"：</span>\s*([^\s<]+)", html)
                    if not mm:
                        mm = re.search(label + r"：</span>([^<\n]+)", html)
                    if mm:
                        info[key] = mm.group(1).strip()
                desc_m = re.search(r'简介：</span>\s*([^<]+)', html)
                desc = desc_m.group(1).strip() if desc_m else ""
                # 线路 tab（文档顺序 = 展示顺序）
                tabs = re.findall(r'>([^<>]{1,12}线路)</a>', html)
                panes = re.findall(r'id="playline\d+" data-sid="(\d+)"', html)
                fs, us = [], []
                for idx, (tab, sid) in enumerate(zip(tabs, panes)):
                    eps_html = self._get("/play-eps/%s-%s/" % (vod_id, sid))
                    try:
                        eps = json.loads(eps_html or "[]")
                    except Exception:
                        eps = []
                    links = []
                    for e in eps:
                        u = e.get("u", "")
                        t = e.get("t", "")
                        if u:
                            links.append("%s$%s" % (t, urljoin(self.host + "/", u)))
                    # 兜底：线路无 AJAX 时取默认 pane0 内静态 li
                    if not links and idx == 0:
                        p0 = re.search(
                            r'id="playline0"[^>]*>(.*?)</div>', html, re.S)
                        if p0:
                            for em in re.finditer(r'href="(/play/\d+-\d+-\d+/)"[^>]*>([^<]+)<', p0.group(1)):
                                links.append("%s$%s" % (em.group(2).strip(),
                                                       urljoin(self.host + "/", em.group(1))))
                    if links:
                        fs.append(tab)
                        us.append("#".join(links))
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

    # 类级搜索节流（跨实例共享，防站点搜索限流页）
    SEARCH_MIN_INTERVAL = 3.5
    _last_search_ts = 0.0

    def searchContent(self, key, quick, pg="1"):
        page = int(pg) if str(pg).isdigit() else 1
        # 搜索为 POST 表单 /diqs/（wd + page）
        data = {"wd": key, "page": str(page)}
        cls = type(self)
        try:
            gap = time.time() - cls._last_search_ts
            if 0 < gap < cls.SEARCH_MIN_INTERVAL:
                time.sleep(cls.SEARCH_MIN_INTERVAL - gap)
        except Exception:
            pass
        html = self._get("/diqs/", data=data)
        for _ in range(2):
            # 命中限流页则退避重试一次
            if ("mac_msg_jump" in html or "请不要频繁" in html):
                try:
                    time.sleep(cls.SEARCH_MIN_INTERVAL)
                    html = self._get("/diqs/", data=data)
                except Exception:
                    break
            else:
                break
        try:
            cls._last_search_ts = time.time()
        except Exception:
            pass
        out = []
        seen = set()
        for it in re.finditer(
                r'<a class="v-thumb stui-vodlist__thumb[^"]*" href="(/dqyd/\d+/)" title="([^"]*)"'
                r'[^>]*data-original="([^"]*)"[^>]*>', html, re.S):
            href, name, pic = it.groups()
            if href in seen:
                continue
            seen.add(href)
            # 导演/主演/类型/地区/年份 紧随 li
            seg = html[it.end():it.end() + 600]
            am = re.search(r'主演：</span>\s*([^<]+)', seg)
            dm = re.search(r'导演：</span>\s*([^<]+)', seg)
            out.append({
                "vod_id": urljoin(self.host + "/", href),
                "vod_name": name.strip(),
                "vod_pic": urljoin(self.host + "/", pic),
                "vod_actor": (am.group(1).strip() if am else ""),
                "vod_director": (dm.group(1).strip() if dm else ""),
                "vod_remark": "",
            })
        pagecount = page
        m = re.search(r"catOpenPicker\(this,\s*\d+\s*,\s*(\d+)", html)
        if m:
            pagecount = int(m.group(1))
        return {"page": page, "pagecount": pagecount, "limit": len(out),
                "total": pagecount * 36, "list": out}

    def playerContent(self, flag, id, vipFlags):
        # id 形如 播放页 URL /play/{id}-{sid}-{nid}/
        html = self._get(id if id.startswith("http") else id)
        src = ""
        m = re.search(r'videoSrc\s*=\s*"([^"]+)"', html)
        if m:
            src = m.group(1).replace("\\/", "/")
        if not src:
            # 兜底：直接找 .m3u8 外链
            m2 = re.search(r'https?://[^"\'<>\s]+\.m3u8', html)
            if m2:
                src = m2.group(0)
        src = urljoin(self.host + "/", src) if src and not src.startswith("http") else src
        parse = 0
        if src:
            parse = 0 if self._media_probe(src) else 1
        return {"parse": parse, "url": src, "header": json.dumps(
            {"User-Agent": UA, "Referer": self.host + "/"})}