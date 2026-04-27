# -*- coding: utf-8 -*-
import requests
import pandas as pd
import os
import re
import json
import time
import random
import struct
from io import BytesIO
from datetime import datetime
from collections import Counter
import logging
from typing import Optional, List, Dict, Tuple

# ===================== 配置部分 =====================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - [%(levelname)s] - %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("bilibili_danmu_collector.log", encoding="utf-8")
    ]
)
logger = logging.getLogger(__name__)

OUTPUT_DIR = r"D:\bilibili_data_tool\bilibili_danmu_output"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ===================== 工具函数 =====================
def get_enhanced_headers(referer_url: str = None) -> Dict[str, str]:
    """获取增强的请求头"""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Accept-Encoding": "gzip, deflate",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
        "Cache-Control": "max-age=0",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "same-site",
        "Pragma": "no-cache",
    }
    if referer_url:
        headers["Referer"] = referer_url
    else:
        headers["Referer"] = "https://www.bilibili.com/"
    return headers

def extract_cid_robust(html: str) -> Optional[int]:
    """多策略提取CID"""
    # 策略1：__INITIAL_STATE__
    try:
        initial_state_pattern = r'window\.__INITIAL_STATE__\s*=\s*({.*?});'
        initial_match = re.search(initial_state_pattern, html, re.DOTALL)
        if initial_match:
            initial_data = json.loads(initial_match.group(1))
            if 'videoData' in initial_data and initial_data['videoData'].get('cid'):
                cid = initial_data['videoData']['cid']
                if cid > 0:
                    logger.info(f"从__INITIAL_STATE__提取到CID: {cid}")
                    return cid
    except Exception:
        pass

    # 策略2：正则匹配
    cid_patterns = [
        r'"cid":(\d+)',
        r'"cid"\s*:\s*(\d+)',
        r'cid=(\d+)',
        r'videoData.*?"cid":(\d+)',
    ]
    all_cids = []
    for pattern in cid_patterns:
        matches = re.findall(pattern, html)
        for m in matches:
            try:
                cid_val = int(m)
                if 1000 < cid_val < 10**12:
                    all_cids.append(cid_val)
            except:
                pass
    if all_cids:
        most_common = Counter(all_cids).most_common(1)[0][0]
        logger.info(f"正则提取到CID: {most_common}")
        return most_common
    return None

def get_video_page(bvid: str) -> Tuple[Optional[str], Optional[int], str]:
    """获取视频页面并提取CID"""
    url = f"https://www.bilibili.com/video/{bvid}"
    headers = get_enhanced_headers(url)
    logger.info(f"请求视频页面: {url}")
    try:
        response = requests.get(url, headers=headers, timeout=15)
        if response.status_code != 200:
            return None, None, f"HTTP {response.status_code}"
        html = response.text
        title_match = re.search(r'<title>(.*?)</title>', html)
        title = title_match.group(1) if title_match else "未知标题"
        if "视频去哪了呢" in title or "不存在" in title:
            return html, None, "视频不存在或已删除"
        cid = extract_cid_robust(html)
        return html, cid, title
    except Exception as e:
        logger.error(f"获取页面失败: {e}")
        return None, None, str(e)

# ===================== Protobuf 弹幕解析 =====================
def read_varint(buf):
    """读取varint编码"""
    result = 0
    shift = 0
    while True:
        byte = buf.read(1)
        if not byte:
            return None
        b = struct.unpack('B', byte)[0]
        result |= (b & 0x7f) << shift
        if not (b & 0x80):
            return result
        shift += 7

def skip_field(buf, wire_type):
    if wire_type == 0:           # varint
        read_varint(buf)
    elif wire_type == 1:         # fixed64
        buf.read(8)
    elif wire_type == 5:         # fixed32
        buf.read(4)
    elif wire_type == 2:         # length-delimited
        length = read_varint(buf)
        if length:
            buf.read(length)

def parse_dm_elem(data: bytes) -> Optional[Dict]:
    """解析单个 DmElem protobuf 消息"""
    try:
        buf = BytesIO(data)
        dm = {}
        while True:
            tag_byte = buf.read(1)
            if not tag_byte:
                break
            tag = struct.unpack('B', tag_byte)[0]
            field_number = tag >> 3
            wire_type = tag & 0x07

            if field_number == 7 and wire_type == 2:   # content
                length = read_varint(buf)
                content_bytes = buf.read(length)
                dm['弹幕内容'] = content_bytes.decode('utf-8', errors='ignore')
            elif field_number == 2 and wire_type == 0: # progress (毫秒)
                val = read_varint(buf)
                if val is not None:
                    dm['时间点(秒)'] = val / 1000.0
            elif field_number == 8 and wire_type == 0: # ctime
                val = read_varint(buf)
                if val is not None:
                    dm['发送时间'] = datetime.fromtimestamp(val).strftime('%Y-%m-%d %H:%M:%S')
            elif field_number == 3 and wire_type == 0: # mode
                dm['弹幕类型'] = read_varint(buf)
            elif field_number == 4 and wire_type == 0: # fontsize
                dm['字体大小'] = read_varint(buf)
            elif field_number == 5 and wire_type == 0: # color
                val = read_varint(buf)
                if val is not None:
                    dm['颜色'] = f"#{val & 0xFFFFFF:06X}"
            elif field_number == 1 and wire_type == 0: # id (int64)
                read_varint(buf)
            elif field_number == 6 and wire_type == 2: # midHash
                length = read_varint(buf)
                buf.read(length)
            else:
                skip_field(buf, wire_type)
        if '弹幕内容' in dm and '时间点(秒)' in dm:
            # 补充默认字段
            dm.setdefault('发送时间', '')
            dm.setdefault('弹幕类型', 0)
            dm.setdefault('字体大小', 25)
            dm.setdefault('颜色', '#FFFFFF')
            return dm
        return None
    except Exception:
        return None

def parse_dm_seg_protobuf(data: bytes) -> List[Dict]:
    """解析分段protobuf数据（DmSegMobileReply）"""
    buf = BytesIO(data)
    dm_list = []
    while True:
        tag_byte = buf.read(1)
        if not tag_byte:
            break
        tag = struct.unpack('B', tag_byte)[0]
        field_number = tag >> 3
        wire_type = tag & 0x07
        if field_number == 1 and wire_type == 2:  # repeated DmElem
            length = read_varint(buf)
            if length is None:
                break
            sub_data = buf.read(length)
            dm = parse_dm_elem(sub_data)
            if dm:
                dm_list.append(dm)
        else:
            skip_field(buf, wire_type)
    return dm_list

def get_danmaku_by_cid(cid: int, bvid: str) -> Optional[List[Dict]]:
    """通过CID获取全部弹幕（分段protobuf接口）"""
    base_url = "https://api.bilibili.com/x/v2/dm/web/seg.so"
    headers = get_enhanced_headers(f"https://www.bilibili.com/video/{bvid}")
    all_danmaku = []
    segment_index = 1
    while True:
        params = {"type": 1, "oid": cid, "segment_index": segment_index}
        try:
            resp = requests.get(base_url, params=params, headers=headers, timeout=15)
            if resp.status_code != 200:
                logger.warning(f"分段 {segment_index} 请求失败")
                break
            data = resp.content
            if len(data) < 20:  # 空包
                break
            danmaku_list = parse_dm_seg_protobuf(data)
            if not danmaku_list:
                break
            all_danmaku.extend(danmaku_list)
            logger.info(f"分段 {segment_index} 获取到 {len(danmaku_list)} 条，累计 {len(all_danmaku)} 条")
            segment_index += 1
            time.sleep(0.3)
        except Exception as e:
            logger.error(f"分段 {segment_index} 异常: {e}")
            break
    return all_danmaku if all_danmaku else None

# ===================== 数据保存 =====================
def save_to_excel(danmaku_list: List[Dict], bvid: str, title: str = "") -> Optional[str]:
    if not danmaku_list:
        return None
    df = pd.DataFrame(danmaku_list)
    df = df.sort_values('时间点(秒)')
    df['时间点(格式化)'] = df['时间点(秒)'].apply(
        lambda x: f"{int(x//3600):02d}:{int((x%3600)//60):02d}:{int(x%60):02d}")
    column_order = ['时间点(秒)', '时间点(格式化)', '弹幕内容', '发送时间', '弹幕类型', '颜色', '字体大小']
    df = df[column_order]
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    safe_title = re.sub(r'[\\/*?:"<>|]', '', title)[:50]
    filename = os.path.join(OUTPUT_DIR, f"danmu_{bvid}_{safe_title}_{ts}.xlsx")
    df.to_excel(filename, index=False, engine='openpyxl')
    logger.info(f"弹幕已保存至: {filename}")
    return filename

# ===================== 视频处理 =====================
def process_single_video(bvid: str) -> bool:
    logger.info(f"开始处理视频: {bvid}")
    print(f"\n📺 处理视频: {bvid}")
    html, cid, title = get_video_page(bvid)
    if not html or not cid:
        print(f"❌ 获取视频信息失败: {title}")
        return False
    print(f"✅ 标题: {title[:50]}...，CID: {cid}")
    print("⏳ 正在获取全部弹幕...")
    danmaku_list = get_danmaku_by_cid(cid, bvid)
    if not danmaku_list:
        print("❌ 未获取到弹幕")
        return False
    print(f"✅ 共获取 {len(danmaku_list)} 条弹幕")
    filename = save_to_excel(danmaku_list, bvid, title)
    if filename:
        print(f"📁 已保存: {filename}")
        try:
            os.startfile(filename)
        except:
            pass
        # 预览
        print("\n📝 弹幕预览:")
        for i, dm in enumerate(danmaku_list[:5], 1):
            t = dm['时间点(秒)']
            ts = f"{int(t//60):02d}:{int(t%60):02d}"
            content = dm['弹幕内容'][:40]
            print(f"  {i}. [{ts}] {content}")
        return True
    return False

def batch_process_videos(bvid_list: List[str]):
    total = len(bvid_list)
    results = {}
    for i, bvid in enumerate(bvid_list, 1):
        print(f"\n{'='*40}\n进度: {i}/{total}\n{'='*40}")
        success = process_single_video(bvid)
        results[bvid] = success
        if i < total:
            time.sleep(random.uniform(2, 4))
    success_count = sum(results.values())
    print(f"\n批量处理完成: 成功 {success_count}/{total}")

def main():
    print("🎯 B站弹幕采集器 (优化版 - 全量弹幕)")
    print("支持获取视频全部弹幕（包括历史弹幕）")
    while True:
        print("\n1. 单个视频  2. 批量视频  3. 退出")
        choice = input("选择: ").strip()
        if choice == '1':
            bvid = input("BV号: ").strip()
            if bvid.startswith("BV"):
                process_single_video(bvid)
        elif choice == '2':
            inp = input("BV号列表(逗号/空格分隔): ").strip()
            bvids = [b.strip() for b in re.split(r'[,\s;，、]+', inp) if b.startswith("BV")]
            if bvids:
                batch_process_videos(bvids)
            else:
                print("未检测到有效BV号")
        elif choice == '3':
            break

if __name__ == "__main__":
    try:
        import requests, pandas
    except ImportError:
        print("请安装依赖: pip install requests pandas openpyxl")
        exit(1)
    main()