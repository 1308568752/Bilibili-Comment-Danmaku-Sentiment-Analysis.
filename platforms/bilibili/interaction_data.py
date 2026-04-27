# interaction_data.py (优化版)
import os
import time
import json
import random
import csv
import re
import math
from datetime import datetime, timedelta
from urllib.parse import urlencode
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import TimeoutException, NoSuchElementException, WebDriverException, StaleElementReferenceException
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# ============== 全局配置 ==============
DEBUG_MODE = True
RESULTS_PER_KEYWORD = 50
COLLECT_DETAILED_STATS = True
MAX_RETRIES = 3
MAX_PAGES = 5
PER_PAGE = 20
OUTPUT_DIR = r"D:\bilibili_data_tool\bilibili_crawl_output"
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ChromeDriver 路径（按实际情况修改）
CHROMEDRIVER_PATH = r"D:\chromedriver-win64\chromedriver.exe"

session = requests.Session()
retry_strategy = Retry(
    total=3,
    backoff_factor=0.5,
    status_forcelist=[429, 500, 502, 503, 504],
    allowed_methods=["HEAD", "GET", "OPTIONS"]
)
adapter = HTTPAdapter(max_retries=retry_strategy)
session.mount("http://", adapter)
session.mount("https://", adapter)

API_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
    "Referer": "https://www.bilibili.com",
    "Origin": "https://www.bilibili.com",
    "Connection": "keep-alive",
    "DNT": "1"
}

# ============== 用户输入函数 ==============
def get_user_input():
    """获取用户输入的关键词、时间范围和采集数量"""
    print("=" * 60)
    print("🔍 搜索参数设置")
    print("=" * 60)
    
    print("\n📝 请输入要搜索的关键词:")
    print("   - 单个关键词: 科技")
    print("   - 多个关键词: 科技,人工智能,机器学习 (用逗号、空格或分号分隔)")
    print("   - 按回车键使用默认关键词'科技'")
    
    keywords_input = input("请输入关键词: ").strip()
    if not keywords_input:
        keywords = ["科技"]
        print("✅ 使用默认关键词: 科技")
    else:
        separators = r'[,\s;，、]+'
        keywords = [kw.strip() for kw in re.split(separators, keywords_input) if kw.strip()]
        print(f"✅ 设置关键词: {', '.join(keywords)}")
    
    print("\n📅 请输入搜索时间范围:")
    print("   - 格式: 2025-01-01")
    print("   - 按回车键使用最近7天")
    
    start_date_input = input("请输入开始日期 (例如: 2025-03-24): ").strip()
    if not start_date_input:
        end_date = datetime.now().date()
        start_date = end_date - timedelta(days=7)
        print(f"✅ 使用默认时间范围: 最近7天 ({start_date} 至 {end_date})")
    else:
        try:
            start_date = datetime.strptime(start_date_input, "%Y-%m-%d").date()
            end_date_input = input("请输入结束日期 (例如: 2025-03-25): ").strip()
            if not end_date_input:
                end_date = datetime.now().date()
            else:
                end_date = datetime.strptime(end_date_input, "%Y-%m-%d").date()
            if start_date > end_date:
                print("⚠️ 开始日期不能晚于结束日期，自动交换")
                start_date, end_date = end_date, start_date
            print(f"✅ 设置时间范围: {start_date} 至 {end_date}")
        except ValueError:
            print("❌ 日期格式错误，使用最近7天")
            end_date = datetime.now().date()
            start_date = end_date - timedelta(days=7)
            print(f"✅ 使用默认时间范围: 最近7天 ({start_date} 至 {end_date})")
    
    START_DATE = start_date.strftime("%Y-%m-%d")
    END_DATE = end_date.strftime("%Y-%m-%d")
    
    print("\n📊 请输入每个关键词的采集数量:")
    print(f"   - 默认: {RESULTS_PER_KEYWORD} 个视频")
    results_input = input(f"请输入采集数量 (默认: {RESULTS_PER_KEYWORD}): ").strip()
    if results_input and results_input.isdigit():
        results_count = int(results_input)
        if results_count < 1:
            print("❌ 采集数量必须大于0，使用默认值")
            results_count = RESULTS_PER_KEYWORD
        print(f"✅ 设置采集数量: {results_count}")
    else:
        results_count = RESULTS_PER_KEYWORD
        print(f"✅ 使用默认采集数量: {results_count}")
    
    return keywords, START_DATE, END_DATE, results_count

# ============== 浏览器初始化（直接指定 chromedriver 路径） ==============
def init_browser():
    print(f"[{datetime.now().strftime('%H:%M:%S')}] 正在初始化浏览器...")
    options = Options()
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--no-sandbox")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-dev-shm-usage")
    prefs = {
        "profile.default_content_setting_values.images": 2,
        "profile.managed_default_content_settings.javascript": 1,
    }
    options.add_experimental_option("prefs", prefs)
    options.add_experimental_option("excludeSwitches", ["enable-automation", "enable-logging"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument("user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36")
    
    try:
        # 直接指定 chromedriver 路径
        if not os.path.exists(CHROMEDRIVER_PATH):
            raise Exception(f"chromedriver 文件未找到: {CHROMEDRIVER_PATH}")
        service = Service(CHROMEDRIVER_PATH)
        driver = webdriver.Chrome(service=service, options=options)
        driver.set_page_load_timeout(30)
        driver.set_script_timeout(30)
        driver.execute_script("""
            Object.defineProperty(navigator, 'webdriver', {
                get: () => undefined
            });
        """)
        print(f"[{datetime.now().strftime('%H:%M:%S')}] ✅ 浏览器初始化成功")
        return driver
    except Exception as e:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] ❌ 浏览器初始化失败: {str(e)}")
        print("请确保已安装 Chrome 浏览器，并正确设置了 chromedriver 路径")
        raise

# ============== 登录管理（优化版） ==============
def check_login_status(driver):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] 验证登录状态...")
    try:
        driver.get("https://space.bilibili.com")
        time.sleep(3)
        try:
            login_buttons = driver.find_elements(By.XPATH, "//button[contains(text(), '登录')]")
            if login_buttons:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ 未登录状态")
                return False
            avatar_elements = driver.find_elements(By.CSS_SELECTOR, 
                ".h-avatar, .header-avatar, .avatar, [class*='avatar'], img[src*='biliavatar']")
            if avatar_elements:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] ✅ 已登录状态")
                return True
            page_text = driver.page_source
            if "未登录" in page_text or "登录" in page_text and "我的主页" not in page_text:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ 页面显示未登录")
                return False
            else:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] ✅ 页面显示已登录")
                return True
        except Exception as e:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ 登录状态检查异常: {str(e)}")
            return False
    except Exception as e:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ 访问空间页面失败: {str(e)}")
        return False

def load_cookies_simple(driver):
    """简化的Cookie加载方法（不再刷新页面）"""
    print(f"[{datetime.now().strftime('%H:%M:%S')}] 请粘贴B站Cookie（格式: key1=value1; key2=value2）:")
    print("提示: 按F12打开开发者工具 -> 网络(Network) -> 点击任意请求 -> 请求头(Request Headers) -> 复制Cookie")
    print("=" * 60)
    cookie_str = input("> ").strip()
    if not cookie_str:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ 未输入Cookie")
        return False
    try:
        driver.get("https://www.bilibili.com")
        time.sleep(2)
        driver.delete_all_cookies()
        time.sleep(1)
        cookies_added = 0
        for item in cookie_str.split(';'):
            item = item.strip()
            if not item or '=' not in item:
                continue
            try:
                name, value = item.split('=', 1)
                name = name.strip()
                value = value.strip()
                cookie_dict = {
                    'name': name,
                    'value': value,
                    'domain': '.bilibili.com',
                    'path': '/',
                    'secure': False,
                    'httpOnly': False
                }
                driver.add_cookie(cookie_dict)
                cookies_added += 1
                if DEBUG_MODE and cookies_added <= 3:
                    print(f"  ✅ 添加Cookie: {name}")
            except Exception as e:
                if DEBUG_MODE:
                    print(f"  ⚠ 跳过无效Cookie: {item[:30]}...")
                continue
        print(f"[{datetime.now().strftime('%H:%M:%S')}] ✅ 成功添加 {cookies_added} 个Cookie")
        # 不再刷新页面，直接返回，后续检查登录状态时会主动访问空间
        return cookies_added > 0
    except Exception as e:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ 加载Cookie失败: {str(e)}")
        return False

def manual_login(driver):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] 🔑 需要手动登录B站账号...")
    print("=" * 60)
    print("请按以下步骤操作:")
    print("1. 浏览器会打开B站登录页面")
    print("2. 使用扫码或账号密码登录")
    print("3. 登录成功后，在此按回车键继续")
    print("=" * 60)
    driver.get("https://passport.bilibili.com/login")
    time.sleep(2)
    input("请在浏览器中登录B站账户，登录完成后在此按回车键继续...")
    if check_login_status(driver):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] ✅ 手动登录成功")
        return True
    else:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ 登录验证失败，请检查是否已成功登录")
        retry = input("是否重试？(y/n): ").strip().lower()
        if retry == 'y':
            return manual_login(driver)
        else:
            return False

# ============== 数据清洗函数 ==============
def clean_number(text):
    if not text or str(text).strip() in ["未知", "无", "-", "", "null", "None"]:
        return "0"
    try:
        text = str(text).strip()
        if "万" in text:
            num_match = re.search(r'(\d+\.?\d*)万', text)
            if num_match:
                num = float(num_match.group(1)) * 10000
                return str(int(num))
            num_match = re.search(r'(\d+)万(\d+)', text)
            if num_match:
                num = int(num_match.group(1)) * 10000 + int(num_match.group(2))
                return str(num)
        num_match = re.search(r'\d+', text)
        return num_match.group(0) if num_match else "0"
    except Exception as e:
        if DEBUG_MODE:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ 数字清洗失败: {text} - {str(e)}")
        return "0"

def get_video_stats_by_api(bvid):
    stats = {
        "播放量": "0", "弹幕数": "0", "点赞数": "0",
        "投币数": "0", "收藏量": "0", "转发数": "0", "评论数": "0",
        "发布时间": "", "cid": "0", "title": ""
    }
    if not bvid or bvid == "未知":
        return stats
    try:
        api_url = f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}"
        for attempt in range(MAX_RETRIES):
            try:
                response = session.get(api_url, headers=API_HEADERS, timeout=10)
                if response.status_code == 200:
                    api_data = response.json()
                    if api_data.get("code") == 0 and api_data.get("data"):
                        data = api_data["data"]
                        stat = data.get("stat", {})
                        title = data.get("title", "")
                        if title:
                            stats["title"] = title
                        pubdate_timestamp = data.get("pubdate")
                        if pubdate_timestamp:
                            try:
                                pubdate_dt = datetime.fromtimestamp(pubdate_timestamp)
                                stats["发布时间"] = pubdate_dt.strftime("%Y-%m-%d %H:%M:%S")
                            except:
                                stats["发布时间"] = str(pubdate_timestamp)
                        cid = data.get("cid", "0")
                        stats["cid"] = str(cid)
                        stats.update({
                            "播放量": str(stat.get("view", "0")),
                            "弹幕数": str(stat.get("danmaku", "0")),
                            "点赞数": str(stat.get("like", "0")),
                            "投币数": str(stat.get("coin", "0")),
                            "收藏量": str(stat.get("favorite", "0")),
                            "转发数": str(stat.get("share", "0")),
                            "评论数": str(stat.get("reply", "0"))
                        })
                        if DEBUG_MODE:
                            print(f"[{datetime.now().strftime('%H:%M:%S')}] ✅ API获取成功: {bvid}")
                        break
            except:
                pass
            if attempt < MAX_RETRIES - 1:
                time.sleep(2 ** attempt)
    except Exception as e:
        if DEBUG_MODE:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ API访问异常: {str(e)}")
    return stats

def extract_up_name(item):
    """从视频卡片元素中提取UP主名称（增强版）"""
    up_name = "未知UP主"
    try:
        selectors = [
            ".bili-video-card__info--author",
            ".up-name",
            "[class*='author']",
            ".bili-video-card__info--author a",
            ".up-name a",
            "a[href*='space.bilibili.com']",
            ".bili-video-card__info--up",
            ".bili-video-card__info--up a",
            ".bili-video-card__info .up-name",
            ".video-card .up-name",
            ".card .up-name"
        ]
        for selector in selectors:
            try:
                elem = item.find_element(By.CSS_SELECTOR, selector)
                text = elem.text.strip()
                if text and text not in ["UP主", "作者", ""]:
                    return text
            except:
                continue
        try:
            elem = item.find_element(By.XPATH, ".//a[contains(@href, 'space.bilibili.com')]")
            text = elem.text.strip()
            if text:
                return text
        except:
            pass
        try:
            elem = item.find_element(By.XPATH, ".//span[contains(@class, 'up')]")
            text = elem.text.strip()
            if text:
                return text
        except:
            pass
        html = item.get_attribute("outerHTML")
        patterns = [
            r'up[-_]name["\']?[^>]*>([^<]+)',
            r'author["\']?[^>]*>([^<]+)',
            r'data-up-name["\']?="([^"]+)"',
            r'<a[^>]*space\.bilibili\.com[^>]*>([^<]+)</a>'
        ]
        for pat in patterns:
            match = re.search(pat, html, re.IGNORECASE)
            if match:
                name = match.group(1).strip()
                if name and name not in ["UP主", "作者", ""]:
                    return name
        try:
            up_spans = item.find_elements(By.XPATH, ".//*[contains(text(), 'UP主')]")
            for span in up_spans:
                try:
                    next_sib = span.find_element(By.XPATH, "following-sibling::*")
                    text = next_sib.text.strip()
                    if text:
                        return text
                except:
                    pass
                parent = span.find_element(By.XPATH, "..")
                parent_text = parent.text.strip()
                if parent_text:
                    cleaned = parent_text.replace("UP主", "").strip()
                    if cleaned:
                        return cleaned
        except:
            pass
    except Exception as e:
        if DEBUG_MODE:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ UP主提取异常: {str(e)}")
    return up_name

def extract_video_info_simple(item, driver, keyword, idx):
    """简化版视频信息提取"""
    try:
        html = item.get_attribute("outerHTML")
        bvid = "未知"
        bv_match = re.search(r'(BV[a-zA-Z0-9]+)', html)
        if bv_match:
            bvid = bv_match.group(1)
        title = f"视频_{idx}"
        title_match = re.search(r'title="([^"]*)"', html)
        if title_match:
            title = title_match.group(1)
        else:
            try:
                title_elem = item.find_element(By.CSS_SELECTOR, 
                    ".bili-video-card__info--tit, .title, [class*='title']")
                title = title_elem.text.strip()
            except:
                pass
        if len(title) > 100:
            title = title[:100] + "..."
        date_str = "未知日期"
        try:
            date_elem = item.find_element(By.CSS_SELECTOR,
                ".bili-video-card__info--date, .pubdate, [class*='date']")
            date_str = date_elem.text.strip()
        except:
            pass
        up_name = extract_up_name(item)
        video_data = {
            "关键词": keyword,
            "标题": title,
            "BV号": bvid,
            "发布时间": date_str,
            "UP主": up_name
        }
        if COLLECT_DETAILED_STATS and bvid != "未知":
            stats = get_video_stats_by_api(bvid)
            video_data.update({
                "播放量": stats["播放量"],
                "弹幕数": stats["弹幕数"],
                "点赞数": stats["点赞数"],
                "投币数": stats["投币数"],
                "收藏量": stats["收藏量"],
                "转发数": stats["转发数"],
                "评论数": stats["评论数"]
            })
        return video_data
    except Exception as e:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ 视频信息提取失败: {str(e)}")
        return None

def search_bilibili_simple(keyword, driver, start_date, end_date, max_results=RESULTS_PER_KEYWORD):
    if not keyword.strip():
        print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ 关键词为空，跳过抓取")
        return []
    all_results = []
    total_pages = min(MAX_PAGES, math.ceil(max_results / PER_PAGE))
    for page in range(1, total_pages + 1):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] 📄 处理第 {page}/{total_pages} 页")
        try:
            params = {
                "keyword": keyword,
                "order": "pubdate",
                "page": page
            }
            try:
                start_dt = datetime.strptime(start_date, "%Y-%m-%d")
                end_dt = datetime.strptime(end_date, "%Y-%m-%d")
                start_ts = int(start_dt.timestamp())
                end_ts = int(end_dt.timestamp()) + 86399
                params["pubtime_begin_s"] = start_ts
                params["pubtime_end_s"] = end_ts
            except:
                pass
            search_url = "https://search.bilibili.com/all?" + urlencode(params)
            print(f"[{datetime.now().strftime('%H:%M:%S')}] 🌐 访问: {search_url[:80]}...")
            driver.get(search_url)
            try:
                WebDriverWait(driver, 10).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, ".bili-video-card, .video-card"))
                )
            except TimeoutException:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ 等待视频卡片超时")
            time.sleep(2)
            video_items = driver.find_elements(By.CSS_SELECTOR,
                ".bili-video-card, .video-card, [class*='video-item'], [class*='video-card']")
            if not video_items:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ 未找到视频卡片")
                break
            print(f"[{datetime.now().strftime('%H:%M:%S')}] 🔎 找到 {len(video_items)} 个视频")
            page_results = []
            for i in range(min(len(video_items), PER_PAGE)):
                try:
                    video_items = driver.find_elements(By.CSS_SELECTOR,
                        ".bili-video-card, .video-card, [class*='video-item']")
                    if i >= len(video_items):
                        break
                    item = video_items[i]
                    result = extract_video_info_simple(item, driver, keyword, i)
                    if result:
                        page_results.append(result)
                        current_count = len(all_results) + len(page_results)
                        print(f"[{datetime.now().strftime('%H:%M:%S')}] 🎬 已获取 {current_count}/{max_results}: {result['标题'][:30]}...")
                    time.sleep(random.uniform(0.5, 1.5))
                except Exception as e:
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ 处理视频 {i+1} 失败: {str(e)}")
                    continue
            all_results.extend(page_results)
            if len(all_results) >= max_results:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] ✅ 已达到目标数量，停止分页")
                break
            if page < total_pages:
                sleep_time = random.uniform(2.0, 4.0)
                print(f"[{datetime.now().strftime('%H:%M:%S')}] ⏳ 翻页延迟 {sleep_time:.1f} 秒")
                time.sleep(sleep_time)
        except Exception as e:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ 搜索过程出错: {str(e)}")
            time.sleep(5)
            continue
    return all_results[:max_results]

def save_to_csv(data, start_date, end_date, filename=None):
    if not data:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ 无数据可保存")
        return False
    if not filename:
        keywords = sorted(set([item.get("关键词", "未知") for item in data]))
        if len(keywords) > 3:
            keyword_str = f"{keywords[0]}_{len(keywords)-1}个关键词"
        else:
            keyword_str = "_".join(keywords)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        date_range = f"{start_date.replace('-', '')}_{end_date.replace('-', '')}"
        filename = f"bilibili_{keyword_str}_{date_range}_{timestamp}.csv"
    file_path = os.path.join(OUTPUT_DIR, filename)
    fieldnames = [
        "关键词", "标题", "BV号", "发布时间", "UP主",
        "播放量", "弹幕数", "点赞数", "投币数", 
        "收藏量", "转发数", "评论数"
    ]
    try:
        with open(file_path, 'w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for row in data:
                temp_row = {field: "" for field in fieldnames}
                temp_row.update(row)
                writer.writerow(temp_row)
        print(f"[{datetime.now().strftime('%H:%M:%S')}] 💾 数据已保存到: {file_path}")
        print(f"[{datetime.now().strftime('%H:%M:%S')}] 📊 共保存 {len(data)} 条记录")
        return True
    except PermissionError:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] ❌ 保存失败：文件被占用")
        return False
    except Exception as e:
        print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ 保存数据失败: {str(e)}")
        return False

def main():
    print("=" * 60)
    print("🚀 B站视频搜索数据采集工具 v2.0（优化版）")
    print("=" * 60)
    print(f"输出目录: {OUTPUT_DIR}")
    keywords, START_DATE, END_DATE, results_count = get_user_input()
    start_time = time.time()
    driver = None
    try:
        driver = init_browser()
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] 请选择登录方式:")
        print("1. 使用Cookie登录")
        print("2. 手动登录")
        choice = input("请选择 (1或2): ").strip()
        if choice == "1":
            if load_cookies_simple(driver) and check_login_status(driver):
                print(f"[{datetime.now().strftime('%H:%M:%S')}] ✅ Cookie登录成功")
            else:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] Cookie登录失败，尝试手动登录")
                if not manual_login(driver):
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] ❌ 登录失败，退出程序")
                    return
        else:
            if not manual_login(driver):
                print(f"[{datetime.now().strftime('%H:%M:%S')}] ❌ 登录失败，退出程序")
                return
        all_data = []
        for i, keyword in enumerate(keywords, 1):
            if not keyword.strip():
                continue
            print(f"\n{'=' * 40}")
            print(f"[{datetime.now().strftime('%H:%M:%S')}] 🔍 开始处理关键词 {i}/{len(keywords)}: {keyword}")
            print(f"{'=' * 40}")
            keyword_data = search_bilibili_simple(keyword, driver, START_DATE, END_DATE, results_count)
            if keyword_data:
                all_data.extend(keyword_data)
                print(f"[{datetime.now().strftime('%H:%M:%S')}] ✅ 关键词 '{keyword}' 获取到 {len(keyword_data)} 条视频数据")
            else:
                print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ 关键词 '{keyword}' 未获取到数据")
            if i < len(keywords):
                delay = random.uniform(3.0, 6.0)
                print(f"[{datetime.now().strftime('%H:%M:%S')}] ⏳ 关键词间延迟 {delay:.1f} 秒")
                time.sleep(delay)
        if all_data:
            save_to_csv(all_data, START_DATE, END_DATE)
        else:
            print(f"[{datetime.now().strftime('%H:%M:%S')}] ⚠ 未获取到任何视频数据")
        elapsed = time.time() - start_time
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] 🎉 采集完成! 总耗时: {elapsed:.1f} 秒")
        print(f"[{datetime.now().strftime('%H:%M:%S')}] 📊 共获取 {len(all_data)} 条视频数据")
    except KeyboardInterrupt:
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] ⛔ 用户手动中断操作!")
        if 'all_data' in locals() and all_data:
            interrupt_filename = f"bilibili_interrupt_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            save_to_csv(all_data, START_DATE, END_DATE, interrupt_filename)
    except Exception as e:
        print(f"\n[{datetime.now().strftime('%H:%M:%S')}] ❌ 主程序出错: {str(e)}")
        import traceback
        traceback.print_exc()
    finally:
        if driver:
            try:
                driver.quit()
                print(f"[{datetime.now().strftime('%H:%M:%S')}] 🚫 浏览器已关闭")
            except:
                pass

if __name__ == "__main__":
    main()