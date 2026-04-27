# bilibili_data_tool/config/bilibili_config.py
import os
from dotenv import load_dotenv

# 加载.env文件中的环境变量
load_dotenv()

# ========== 采集限制配置 ==========
VIDEO_LIMIT = 900  # 单关键词采集视频上限
COMMENT_LIMIT = 500  # 单视频评论采集上限
SCROLL_TIMES = 10   # 页面滚动加载次数（越多加载越多视频）

# ========== 时间等待配置（反爬关键） ==========
WAIT_MIN = 2.0      # 最小随机等待时间（秒）
WAIT_MAX = 5.0      # 最大随机等待时间（秒）
PAGE_LOAD_TIMEOUT = 30  # 页面加载超时时间
ELEMENT_WAIT_TIMEOUT = 10  # 元素加载等待超时时间

# ========== 路径配置 ==========
COOKIES_PATH = os.getenv("BILIBILI_COOKIES_PATH", "config/bilibili_cookies.json")  # Cookies文件路径
NEGATIVE_WORDS_PATH = "analysis/sentiment/bilibili_sentiment/tsinghua.negative.gb.txt"  # 消极词库路径
OUTPUT_DIR = os.getenv("BILIBILI_OUTPUT_DIR", "output")  # 输出目录

# ========== 搜索配置 ==========
# 从.env读取关键词，默认值为"游戏,数码,科技"
KEYWORDS = os.getenv("BILIBILI_KEYWORDS", "游戏,科技").split(",")
SEARCH_ORDER = "click"  # 排序方式：click(播放量)/pubdate(发布时间)/danmaku(弹幕数)
DURATION_FILTER = 0     # 时长筛选：0(全部)/1(0-10分钟)/2(10-30分钟)/3(30分钟+)

# ========== 浏览器配置 ==========
HEADLESS_MODE = os.getenv("BILIBILI_HEADLESS", "False").lower() == "true"  # 无头模式（无界面运行）
# 随机User-Agent列表（反爬）
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 11.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Edge/128.0.0.0 Safari/537.36"
]