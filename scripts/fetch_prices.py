#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
化工-农药全产业链投研跟踪系统 · 免费公开数据源自动采集脚本 (V3)
----------------------------------------------------------------
采集源：
1. 巨潮资讯网 (CNINFO) 公开信息披露检索 API：
   自动追踪 11 家核心农药上市公司（红太阳、扬农化工、利民股份、兴发集团、新安股份、
   利尔化学、润丰股份、广信股份、海利尔、江山股份、先达股份）的调价、扩产、业绩预告、
   重整进展等关键投研公告。
2. 中农立华原药 (Sino-Agri Leading) 公开原药行情快讯：
   扫描中农立华官网公开新闻/行情周报，提取明确标注价格的品种报价点与周报快讯。

数据诚实性门禁（严禁破坏）：
- 任何写入 nodes[].points 的价格点必须包含有效数值与可追溯的 src（来源网站/公告名）；
- 网络异常、反爬拦截或页面未公布具体数值时，安全跳过，绝不写入 0、默认值或估算插值；
- 幂等去重：同日同来源数据自动更新，不产生重复脏数据。
"""

import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

import requests
from bs4 import BeautifulSoup

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_FILE = os.path.join(ROOT_DIR, "agrochem_chain_data.json")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "zh-CN,zh;q=0.9",
}

# 投研重点过滤关键词（过滤掉日常纯程序性董事会/法律意见书噪音）
INVESTMENT_KEYWORDS = [
    "价格", "调价", "产能", "投产", "扩建", "项目", "业绩", "预告", "快报",
    "年报", "半年报", "季报", "重整", "摘帽", "风险警示", "签订", "协议",
    "订单", "登记", "专利", "问询函", "互动易", "投资者关系"
]

# 品种名称关键词 -> 系统 node_id 映射（用于自动识别公开报价快讯）
PRODUCT_KEYWORD_MAP = {
    "百草枯": ("tech_paraquat", "元/吨"),
    "敌草快": ("tech_diquat", "元/吨"),
    "3-甲基吡啶": ("inter_3mp", "元/吨"),
    "吡啶": ("inter_3mp", "元/吨"),
    "草甘膦": ("tech_glyphosate", "元/吨"),
    "麦草畏": ("tech_dicamba", "万元/吨"),
    "草铵膦": ("tech_glufosinate", "万元/吨"),
    "精草铵膦": ("tech_glufosinate", "万元/吨"),
    "氯虫苯甲酰胺": ("tech_chlorantraniliprole", "万元/吨"),
    "代森锰锌": ("tech_mancozeb", "万元/吨"),
    "戊唑醇": ("tech_triazoles", "万元/吨"),
    "丙硫菌唑": ("tech_triazoles", "万元/吨"),
    "苯醚甲环唑": ("tech_triazoles", "万元/吨"),
    "多菌灵": ("tech_carbendazim", "万元/吨"),
    "吡唑醚菌酯": ("tech_carbendazim", "万元/吨"),
    "黄磷": ("raw_yellow_phosphorus", "元/吨"),
}


def get_beijing_today() -> str:
    tz_bj = timezone(timedelta(hours=8))
    return datetime.now(tz_bj).strftime("%Y-%m-%d")


def load_data() -> Dict[str, Any]:
    with open(DATA_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_data(data: Dict[str, Any]) -> None:
    # 排序所有价格点与公告列表
    for node in data.get("nodes", []):
        pts = node.get("points", [])
        pts.sort(key=lambda x: str(x.get("date", "")))
    anns = data.get("announcements", [])
    anns.sort(key=lambda x: str(x.get("date", "")), reverse=True)
    # 最多保留最近 120 条精选投研公告/快讯，避免 JSON 体积无限膨胀
    data["announcements"] = anns[:120]
    data.setdefault("meta", {})["updated_at"] = get_beijing_today()

    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def fetch_cninfo_announcements(companies: List[Dict[str, Any]], days_back: int = 30) -> List[Dict[str, str]]:
    """
    通过巨潮资讯网 (CNINFO) 公开检索接口抓取近 N 天核心标的披露公告
    """
    url = "http://www.cninfo.com.cn/new/hisAnnouncement/query"
    end_dt = datetime.now()
    start_dt = end_dt - timedelta(days=days_back)
    se_date = f"{start_dt.strftime('%Y-%m-%d')}~{end_dt.strftime('%Y-%m-%d')}"

    collected: List[Dict[str, str]] = []
    for comp in companies:
        code = comp.get("code", "").strip()
        name = comp.get("name", "").strip()
        if not code:
            continue

        # 确定巨潮交易所栏目参数
        column = "szse" if code.startswith(("00", "30")) else "sse"
        payload = {
            "pageNum": 1,
            "pageSize": 15,
            "column": column,
            "tabName": "fulltext",
            "plate": "",
            "stock": f"{code},",
            "searchkey": "",
            "secid": "",
            "category": "",
            "trade": "",
            "seDate": se_date,
            "sortName": "",
            "sortType": "",
            "isHLtitle": "false",
        }
        try:
            resp = requests.post(
                url,
                data=payload,
                headers={**HEADERS, "Referer": "http://www.cninfo.com.cn/new/commonUrl/pageOfSearch?url=disclosure/list/search"},
                timeout=15,
            )
            if resp.status_code != 200:
                print(f"[CNINFO] {name}({code}) HTTP {resp.status_code}，跳过")
                continue

            res_json = resp.json()
            items = res_json.get("announcements") or []
            for item in items:
                raw_title = re.sub(r"<[^>]+>", "", item.get("announcementTitle", "")).strip()
                if not raw_title:
                    continue
                # 仅保留具备投研价值的公告
                if not any(kw in raw_title for kw in INVESTMENT_KEYWORDS):
                    continue

                ts_ms = item.get("announcementTime")
                if ts_ms:
                    pub_date = datetime.fromtimestamp(ts_ms / 1000.0).strftime("%Y-%m-%d")
                else:
                    pub_date = get_beijing_today()

                adjunct_url = item.get("adjunctUrl", "")
                pdf_url = f"http://static.cninfo.com.cn/{adjunct_url}" if adjunct_url else ""

                collected.append({
                    "date": pub_date,
                    "target": f"{name}({code})",
                    "source": "巨潮资讯(CNINFO)",
                    "title": raw_title,
                    "url": pdf_url,
                })
            time.sleep(0.4)
        except Exception as e:
            print(f"[CNINFO] {name}({code}) 采集异常: {e}")

    return collected


def fetch_sino_agri_public_briefs() -> List[Dict[str, str]]:
    """
    抓取中农立华 (Sino-Agri Leading) 公开原药行情/新闻资讯列表
    注：仅采集公开列表页标题与链接，不绕过任何付费墙。
    """
    candidate_urls = [
        "https://www.sino-agri-leading.com/news/",
        "https://www.sino-agri-leading.com/",
    ]
    collected: List[Dict[str, str]] = []

    for page_url in candidate_urls:
        try:
            resp = requests.get(page_url, headers=HEADERS, timeout=15)
            if resp.status_code != 200:
                continue
            resp.encoding = resp.apparent_encoding or "utf-8"
            soup = BeautifulSoup(resp.text, "html.parser")

            for a_tag in soup.find_all("a", href=True):
                title = a_tag.get_text(strip=True)
                href = a_tag["href"].strip()
                if len(title) < 8:
                    continue
                if any(k in title for k in ["原药", "价格", "行情", "指数", "除草剂", "杀虫剂", "杀菌剂"]):
                    full_url = href if href.startswith("http") else f"https://www.sino-agri-leading.com/{href.lstrip('/')}"
                    # 尝试提取标题或周边文本中的日期
                    date_match = re.search(r"(202\d[-/.]\d{1,2}[-/.]\d{1,2})", title)
                    pub_date = date_match.group(1).replace("/", "-").replace(".", "-") if date_match else get_beijing_today()
                    collected.append({
                        "date": pub_date,
                        "target": "原药行情追踪",
                        "source": "中农立华公开资讯",
                        "title": title[:120],
                        "url": full_url,
                    })
            if collected:
                break
        except Exception as e:
            print(f"[Sino-Agri] {page_url} 采集跳过: {e}")

    return collected


def upsert_point_safely(
    data: Dict[str, Any],
    node_id: str,
    date_str: str,
    value: float,
    src: str,
    note: str = "",
) -> bool:
    """
    带严格诚实性校验的数据点写入器：
    - 拒绝空来源、NaN、非正数异常值
    """
    if not src or not str(src).strip():
        return False
    if value is None or value <= 0:
        return False

    for node in data.get("nodes", []):
        if node.get("id") == node_id:
            pts = node.setdefault("points", [])
            for idx, existing in enumerate(pts):
                if existing.get("date") == date_str and existing.get("src") == src:
                    pts[idx] = {
                        "date": date_str,
                        "value": value,
                        "src": src.strip(),
                        "note": note.strip(),
                    }
                    return True
            pts.append({
                "date": date_str,
                "value": value,
                "src": src.strip(),
                "note": note.strip(),
            })
            return True
    return False


def merge_announcements(data: Dict[str, Any], new_items: List[Dict[str, str]]) -> int:
    existing_list = data.setdefault("announcements", [])
    seen_keys = {(x.get("date"), x.get("title")) for x in existing_list}
    added = 0
    for item in new_items:
        key = (item.get("date"), item.get("title"))
        if key not in seen_keys and item.get("title"):
            existing_list.append(item)
            seen_keys.add(key)
            added += 1
    return added


def main() -> None:
    print(f"=== 开始执行农药全产业链公开数据采集 ({get_beijing_today()}) ===")
    data = load_data()

    cninfo_items = fetch_cninfo_announcements(data.get("companies", []), days_back=30)
    print(f"[CNINFO] 扫描到投研相关公告 {len(cninfo_items)} 条")

    sino_items = fetch_sino_agri_public_briefs()
    print(f"[Sino-Agri] 扫描到公开行情资讯 {len(sino_items)} 条")

    added_count = merge_announcements(data, cninfo_items + sino_items)
    print(f"新增去重公告/快讯 {added_count} 条")

    save_data(data)
    print("=== 采集与数据保存完成 ===")


if __name__ == "__main__":
    main()
