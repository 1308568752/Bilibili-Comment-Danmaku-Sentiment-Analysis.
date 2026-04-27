# comments_crawler.py (优化最终版)
import requests
import json
import time
import pandas as pd
from datetime import datetime
import os
import sys
import random
import re
import logging
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
import openpyxl
from openpyxl.utils import get_column_letter

# ----- 日志配置 -----
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# ----- 常量 -----
OUTPUT_DIR = r"D:\bilibili_data_tool\bilibili_comment_output"
MAX_SUB_REPLY_DEPTH = 3   # 子评论递归深度
MAX_SUB_REPLY_COUNT = 200 # 单条评论最多展开的子评论数

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:109.0) Gecko/20100101 Firefox/115.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15",
]

# ----- 请求会话 -----
def create_session():
    session = requests.Session()
    retry = Retry(
        total=5,
        connect=3,
        read=3,
        backoff_factor=0.5,
        status_forcelist=[412, 429, 500, 502, 503, 504],
        allowed_methods=["GET", "POST"]
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session

session = create_session()

def get_headers(bvid, cookie):
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Referer": f"https://www.bilibili.com/video/{bvid}",
        "Origin": "https://www.bilibili.com",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Cookie": cookie,
    }

def format_time(timestamp):
    try:
        return datetime.fromtimestamp(timestamp).strftime('%Y-%m-%d %H:%M:%S')
    except:
        return "时间错误"

def clean_filename(title):
    return re.sub(r'[\\/*?:"<>|]', '', title).strip()[:50]

# ----- API 请求 -----
def get_video_info(bvid, cookie):
    url = "https://api.bilibili.com/x/web-interface/view"
    params = {"bvid": bvid}
    try:
        resp = session.get(url, params=params, headers=get_headers(bvid, cookie), timeout=10)
        data = resp.json()
        if data['code'] == 0:
            return data['data']['aid'], data['data']['title']
        else:
            logger.error(f"视频信息获取失败: {data['message']}")
            return None, None
    except Exception as e:
        logger.error(f"请求视频信息异常: {e}")
        return None, None

def get_comments_page(aid, page, sort, cookie, bvid):
    url = "https://api.bilibili.com/x/v2/reply"
    params = {
        "type": 1,
        "oid": aid,
        "pn": page,
        "sort": sort,
        "ps": 20,
    }
    try:
        resp = session.get(url, params=params, headers=get_headers(bvid, cookie), timeout=10)
        if resp.status_code == 412:
            logger.warning("触发频率限制，等待10秒...")
            time.sleep(10)
            return None, 0
        data = resp.json()
        if data['code'] != 0:
            logger.warning(f"评论API错误: {data['message']}")
            return None, 0
        return data, data['data']['page']['count']
    except Exception as e:
        logger.error(f"请求评论异常: {e}")
        return None, 0

def fetch_all_sub_replies(aid, root_rpid, cookie, bvid, depth=0):
    if depth >= MAX_SUB_REPLY_DEPTH:
        return []
    url = "https://api.bilibili.com/x/v2/reply/reply"
    sub_replies = []
    page = 1
    while True:
        params = {
            "type": 1,
            "oid": aid,
            "root": root_rpid,
            "pn": page,
            "ps": 20,
        }
        try:
            resp = session.get(url, params=params, headers=get_headers(bvid, cookie), timeout=10)
            if resp.status_code != 200:
                break
            data = resp.json()
            if data['code'] != 0:
                break
            replies = data['data'].get('replies', [])
            if not replies:
                break
            for reply in replies:
                sub_replies.append(reply)
                if reply.get('rcount', 0) > 0:
                    sub_replies.extend(
                        fetch_all_sub_replies(aid, reply['rpid'], cookie, bvid, depth+1)
                    )
            page += 1
            time.sleep(0.5)
            if len(sub_replies) >= MAX_SUB_REPLY_COUNT:
                break
        except:
            break
    return sub_replies

def parse_comment(reply, parent_id="主评论", comment_type="普通"):
    return {
        "评论ID": reply['rpid'],
        "父评论ID": parent_id,
        "用户名": reply['member']['uname'],
        "评论内容": reply['content']['message'],
        "点赞数": reply['like'],
        "评论时间": format_time(reply['ctime']),
        "层级": "主评论" if parent_id == "主评论" else "子评论",
        "回复数": reply.get('rcount', 0),
        "评论类型": comment_type,
    }

def collect_all_comments(aid, cookie, bvid, max_pages=200, sort=0):
    """收集所有评论，返回列表字典与总评论数"""
    all_items = []
    total_comments = 0

    # 置顶评论
    top_url = "https://api.bilibili.com/x/v2/reply/main"
    params = {"type": 1, "oid": aid, "mode": 3}
    try:
        resp = session.get(top_url, params=params, headers=get_headers(bvid, cookie), timeout=10)
        data = resp.json()
        if data['code'] == 0 and data['data'].get('upper'):
            top = data['data']['upper']
            all_items.append(parse_comment(top, parent_id="置顶评论", comment_type="置顶"))
    except:
        pass

    # 主评论分页
    for page in range(1, max_pages + 1):
        data, total = get_comments_page(aid, page, sort, cookie, bvid)
        if data is None:
            if page == 1:
                logger.error("首页请求失败，停止")
                break
            else:
                logger.warning(f"第{page}页请求失败，跳过")
                continue
        if page == 1:
            total_comments = total

        replies = data['data'].get('replies', [])
        if not replies:
            logger.info("已无更多评论")
            break

        for reply in replies:
            all_items.append(parse_comment(reply))
            # 处理子评论，确保 sub_list 不为 None
            sub_list = reply.get('replies') or []
            all_rcount = reply.get('rcount', 0)
            if all_rcount > len(sub_list):
                logger.debug(f"评论 {reply['rpid']} 递归获取子评论 (已有{len(sub_list)}/{all_rcount})")
                sub_list = fetch_all_sub_replies(aid, reply['rpid'], cookie, bvid)
            for sub in sub_list:
                all_items.append(parse_comment(sub, parent_id=reply['rpid'], comment_type="回复"))

        logger.info(f"第{page}页完成，已累计 {len(all_items)} 条评论")
        # 动态延迟
        elapsed = time.time() - getattr(collect_all_comments, '_last_time', time.time())
        collect_all_comments._last_time = time.time()
        if elapsed < 1.5:
            time.sleep(random.uniform(1.0, 2.0))

        # 每5页保存中间结果
        if page % 5 == 0:
            df_temp = pd.DataFrame(all_items)
            temp_file = os.path.join(OUTPUT_DIR, f"temp_{bvid}_page{page}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx")
            df_temp.to_excel(temp_file, index=False)
            logger.info(f"中间结果已保存: {temp_file}")

    return all_items, total_comments

def save_final_excel(items, bvid, title):
    df = pd.DataFrame(items)
    if df.empty:
        return None
    df.insert(0, '层级标识', df['层级'].apply(lambda x: "▶" if x == "主评论" else ("└└─" if x == "子评论" else "")))
    df = df.sort_values("点赞数", ascending=False)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = f"【{bvid}】{clean_filename(title)}_{ts}.xlsx"
    filepath = os.path.join(OUTPUT_DIR, filename)
    with pd.ExcelWriter(filepath, engine='openpyxl') as writer:
        df.to_excel(writer, index=False, sheet_name='评论')
        ws = writer.sheets['评论']
        widths = {'层级标识': 8, '评论ID': 12, '父评论ID': 12, '用户名': 15, '评论内容': 50,
                  '点赞数': 10, '评论时间': 18, '层级': 8, '回复数': 8, '评论类型': 8}
        for idx, col in enumerate(df.columns):
            ws.column_dimensions[get_column_letter(idx+1)].width = widths.get(col, 15)
        for cell in ws[1]:
            cell.font = openpyxl.styles.Font(bold=True)
    logger.info(f"文件已保存: {filepath}")
    return filepath

def print_summary(df, total):
    if df.empty:
        return
    print("\n📊 数据摘要:")
    print(f"视频总计评论 (API返回): {total}")
    print(f"实际抓取: {len(df)} 条")
    top_n = df[df['评论类型'] == '置顶']
    main_n = df[df['层级'] == '主评论']
    print(f"置顶: {len(top_n)} 条, 主评论: {len(main_n)} 条")
    top_likes = df.nlargest(5, '点赞数')[['用户名', '点赞数', '评论内容']]
    print("👍 点赞前5:")
    for _, row in top_likes.iterrows():
        content = str(row['评论内容'])[:60]
        print(f"   {row['用户名']} ({row['点赞数']}赞): {content}")

def main():
    print("🎯 B站评论采集器 (优化最终版)")
    cookie = input("请输入B站Cookie: ").strip()
    if not cookie:
        print("❌ 未输入Cookie")
        return
    bvid = input("请输入BV号: ").strip()
    if not bvid.startswith("BV"):
        print("❌ BV号格式错误")
        return
    max_pages = int(input("最大抓取页数 (默认200): ") or 200)
    sort = int(input("排序方式 (0=热度, 2=时间, 默认0): ") or 0)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    aid, title = get_video_info(bvid, cookie)
    if not aid:
        print("无法获取视频信息，请检查BV号或Cookie")
        return
    print(f"视频: {title[:40]}... (aid={aid})")

    items, total = collect_all_comments(aid, cookie, bvid, max_pages=max_pages, sort=sort)
    if not items:
        print("未获取到评论")
        return
    df = pd.DataFrame(items)
    saved = save_final_excel(items, bvid, title)
    print_summary(df, total)
    if saved and sys.platform.startswith('win'):
        try:
            os.startfile(saved)
        except:
            pass
    input("\n按Enter退出...")

if __name__ == "__main__":
    try:
        import openpyxl
    except ImportError:
        print("需要 openpyxl 库，请执行: pip install openpyxl")
        sys.exit(1)
    main()