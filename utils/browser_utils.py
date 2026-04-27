# bilibili_data_tool/utils/browser_utils.py
import random
import time
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import SessionNotCreatedException
from config.bilibili_config import (
    HEADLESS_MODE, USER_AGENTS, PAGE_LOAD_TIMEOUT,
    ELEMENT_WAIT_TIMEOUT, WAIT_MIN, WAIT_MAX
)

def init_browser():
    """初始化Chrome浏览器（带反爬配置）"""
    chrome_options = Options()
    
    # 反爬核心配置（避免被B站识别为爬虫）
    chrome_options.add_argument('--disable-blink-features=AutomationControlled')
    chrome_options.add_experimental_option('excludeSwitches', ['enable-automation'])
    chrome_options.add_experimental_option('useAutomationExtension', False)
    chrome_options.add_argument('--no-sandbox')
    chrome_options.add_argument('--disable-dev-shm-usage')
    chrome_options.add_argument('--ignore-certificate-errors')
    chrome_options.add_argument(f'user-agent={random.choice(USER_AGENTS)}')
    
    # 无头模式（无界面运行，如需可视化可关闭）
    if HEADLESS_MODE:
        chrome_options.add_argument('--headless=new')
    
    # 初始化驱动
    try:
        driver = webdriver.Chrome(options=chrome_options)
        # 覆盖WebDriver指纹（关键反爬步骤）
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        driver.set_page_load_timeout(PAGE_LOAD_TIMEOUT)
        print("✅ 浏览器初始化成功")
        return driver
    except SessionNotCreatedException as e:
        print(f"❌ 浏览器初始化失败（驱动版本不匹配）：{e}")
        raise  # 抛出异常，提示用户修复驱动
    except Exception as e:
        print(f"❌ 浏览器初始化异常：{e}")
        raise

def random_wait(min_time=None, max_time=None):
    """随机等待，模拟人类操作（反爬）"""
    min_t = min_time or WAIT_MIN
    max_t = max_time or WAIT_MAX
    wait_time = random.uniform(min_t, max_t)
    time.sleep(wait_time)
    return wait_time

def wait_for_element(driver, by, value):
    """等待元素加载完成，避免元素未渲染导致的提取失败"""
    try:
        element = WebDriverWait(driver, ELEMENT_WAIT_TIMEOUT).until(
            EC.presence_of_element_located((by, value))
        )
        return element
    except Exception as e:
        print(f"❌ 元素加载超时：{value} → {e}")
        return None

def simulate_human_scroll(driver, scroll_times):
    """模拟人类滚动页面，加载更多内容"""
    for _ in range(scroll_times):
        scroll_height = random.randint(500, 1500)  # 随机滚动高度
        driver.execute_script(f"window.scrollBy(0, {scroll_height});")
        random_wait(0.5, 1.5)  # 滚动后短暂等待
    print("✅ 模拟人类滚动完成")