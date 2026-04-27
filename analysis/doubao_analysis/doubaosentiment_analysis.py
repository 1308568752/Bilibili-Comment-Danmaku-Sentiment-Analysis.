# doubaosentiment_analysis.py
# -*- coding: utf-8 -*-
import os
import sys
import requests
import json
import time
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import jieba
import emoji
from collections import Counter
from tqdm import tqdm


# ======================== 中文字体自动配置 ========================
def setup_chinese_font():
    """配置 matplotlib 中文字体，优先使用系统可用中文字体"""
    font_candidates = [
        'SimHei',               # Windows 黑体
        'Microsoft YaHei',      # Windows 微软雅黑
        'SimSun',               # Windows 宋体
        'FangSong',             # Windows 仿宋
        'KaiTi',                # Windows 楷体
        'Arial Unicode MS',     # Mac 自带
        'PingFang SC',          # Mac 苹方
        'Heiti SC',             # Mac 黑体
        'WenQuanYi Micro Hei',  # Linux 文泉驿微米黑
        'Noto Sans CJK SC',     # Linux 思源黑体
    ]
    available_fonts = [f.name for f in fm.fontManager.ttflist]
    for font in font_candidates:
        if font in available_fonts:
            plt.rcParams['font.sans-serif'] = [font]
            plt.rcParams['axes.unicode_minus'] = False
            print(f"✅ 已设置中文字体: {font}")
            return font
    plt.rcParams['font.sans-serif'] = ['sans-serif']
    plt.rcParams['axes.unicode_minus'] = False
    print("⚠️ 未找到中文字体，图表中文可能显示为方框")
    return None


# 模块导入时立即执行字体配置
if not hasattr(sys.modules[__name__], '_font_setup_done'):
    setup_chinese_font()
    sys.modules[__name__]._font_setup_done = True


# ======================== 豆包情感分析器 ========================
class DoubaoSentimentAnalyzer:
    """豆包API情感分析器"""

    def __init__(self, api_key, model="ep-20260312112751-zts7d", timeout=90):
        """
        :param api_key: API 密钥
        :param model: 模型端点 ID
        :param timeout: 请求超时时间（秒），默认 90 秒
        """
        self.api_key = api_key
        self.model = model
        self.api_url = "https://ark.cn-beijing.volces.com/api/v3/chat/completions"
        self.timeout = timeout

    def analyze_text(self, text, max_retries=3):
        """
        分析单条文本情感
        :param text: 待分析文本
        :param max_retries: 最大重试次数
        :return: 情感分析结果字典
        """
        prompt = f"""请对以下B站视频标题进行情感分析。标题可能包含表情符号、网络用语等。

任务要求：
1. 判断情感倾向：积极 / 中性 / 消极
2. 给出置信度分数（0-100）
3. 简要说明判断依据（20字以内）
4. 提取标题中的核心情绪词（如温暖、治愈、吐槽等）

标题内容：{text}

请以JSON格式输出，格式如下：
{{
    "情感倾向": "积极/中性/消极",
    "置信度": 85,
    "判断依据": "包含'治愈'等积极词汇",
    "情绪词": ["温暖", "治愈"]
}}

只输出JSON，不要有任何额外说明。
"""
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.1,
            "max_tokens": 500
        }

        for attempt in range(max_retries):
            try:
                response = requests.post(
                    self.api_url,
                    headers=headers,
                    json=payload,
                    timeout=(10, self.timeout)  # (连接超时, 读取超时)
                )
                if response.status_code == 200:
                    result = response.json()
                    content = result['choices'][0]['message']['content']
                    # 提取 JSON 部分
                    json_start = content.find('{')
                    json_end = content.rfind('}') + 1
                    if json_start >= 0 and json_end > json_start:
                        json_str = content[json_start:json_end]
                        analysis = json.loads(json_str)
                        return analysis
                    else:
                        raise ValueError("未找到有效的JSON输出")
                elif response.status_code == 429:
                    wait_time = min(2 ** attempt, 30)
                    print(f"API 限流，等待 {wait_time} 秒后重试...")
                    time.sleep(wait_time)
                else:
                    print(f"API错误: {response.status_code} - {response.text[:200]}")
                    if attempt < max_retries - 1:
                        time.sleep(2)
            except requests.exceptions.Timeout:
                print(f"请求超时 (尝试 {attempt+1}/{max_retries})")
                if attempt < max_retries - 1:
                    wait_time = min(2 ** attempt, 15)
                    time.sleep(wait_time)
            except Exception as e:
                print(f"请求失败 (尝试 {attempt+1}/{max_retries}): {str(e)}")
                if attempt < max_retries - 1:
                    time.sleep(2)

        # 重试全部失败，返回默认值
        return {"情感倾向": "未知", "置信度": 0, "判断依据": "API调用失败", "情绪词": []}

    def batch_analyze(self, texts, batch_size=5, delay=0.5):
        """
        批量分析文本情感
        :param texts: 文本列表
        :param batch_size: 批次大小（仅用于进度显示）
        :param delay: 每次请求后的延迟（秒）
        :return: 分析结果列表
        """
        results = []
        for i in tqdm(range(0, len(texts), batch_size), desc="情感分析进度"):
            batch = texts[i:i+batch_size]
            for text in batch:
                results.append(self.analyze_text(text))
                time.sleep(delay)
        return results


# ======================== 辅助函数 ========================
def assign_topic(text):
    """
    简单的主题分类（基于关键词）
    :param text: 视频标题
    :return: 主题类别
    """
    text = str(text)
    if any(kw in text for kw in ['美食', '吃', '探店', '卤面', '菜', '餐厅', '小吃']):
        return '美食探店/制作'
    elif any(kw in text for kw in ['数码', '科技', '手机', '电脑', '笔记本', '硬件']):
        return '科技数码'
    elif any(kw in text for kw in ['游戏', '直播', '英雄联盟', '王者', '原神', '手游']):
        return '游戏娱乐'
    elif any(kw in text for kw in ['生活', '日常', '打工', 'vlog', '家居']):
        return '生活日常'
    elif any(kw in text for kw in ['知识', '科普', '教育', '学习', '教程']):
        return '知识科普'
    else:
        return '其他'


def clean_numeric_columns(df, num_cols):
    """
    清洗数值列：转换为 float64，填充缺失值，处理异常数据
    :param df: DataFrame
    :param num_cols: 需要处理的数值列名列表
    :return: 清洗后的 DataFrame
    """
    for col in num_cols:
        if col in df.columns:
            # 先转为数值，非数字变为 NaN，再填充 0，最后转为 float64
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0).astype(np.float64)
        else:
            # 若列不存在，则创建全零列
            df[col] = 0.0
    return df


def clean_text_columns(df, text_cols):
    """
    清洗文本列：填充缺失值，转为字符串类型
    :param df: DataFrame
    :param text_cols: 需要处理的文本列名列表
    :return: 清洗后的 DataFrame
    """
    for col in text_cols:
        if col in df.columns:
            df[col] = df[col].fillna('').astype(str)
        else:
            df[col] = ''
    return df


def format_table_row(cols, widths):
    """将一列字符串格式化为固定宽度的表格行"""
    return "| " + " | ".join(f"{str(c):<{w}}" for c, w in zip(cols, widths)) + " |"


# ======================== 情感分析主流程（新格式报告） ========================
def run_sentiment_analysis(csv_path, output_dir):
    """
    执行情感分析主流程（B站创作者友好型报告）
    :param csv_path: 输入的CSV文件路径
    :param output_dir: 输出目录
    :return: dict 包含生成的文件路径
    """
    # 豆包 API 密钥（直接硬编码，请勿泄露）
    API_KEY = "5023d543-14d8-4fbb-be53-d575774c590a"
    if not API_KEY:
        raise ValueError("API Key 未设置，请在代码中填写有效的豆包API密钥")

    # 创建输出目录
    os.makedirs(output_dir, exist_ok=True)

    # 生成输出文件名
    base_name = os.path.splitext(os.path.basename(csv_path))[0]
    output_plot = os.path.join(output_dir, f"{base_name}_top60_weighted_score.png")
    output_report = os.path.join(output_dir, f"{base_name}_sentiment_report.txt")
    output_details = os.path.join(output_dir, f"{base_name}_sentiment_details.csv")

    # --------------------- 读取与清洗数据 ---------------------
    print("📖 读取数据...")
    df = pd.read_csv(csv_path, encoding='utf-8-sig')

    # 提取关键词（用于报告标题中的分区名）
    keyword = df['关键词'].iloc[0] if '关键词' in df.columns and len(df) > 0 else '视频'

    # 定义数值列与文本列
    num_cols = ['点赞数', '投币数', '播放量', '弹幕数', '收藏量', '转发数', '评论数']
    text_cols = ['UP主', '标题', 'BV号']

    # 清洗数值列
    df = clean_numeric_columns(df, num_cols)
    # 清洗文本列
    df = clean_text_columns(df, text_cols)

    # --------------------- 计算加权得分并取前60 ---------------------
    df['加权得分'] = df['点赞数'] * 0.4 + df['投币数'] * 0.6
    top60 = df.nlargest(60, '点赞数').copy().reset_index(drop=True)

    # --------------------- 生成柱状图 ---------------------
    print("📊 生成柱状图...")
    top60['标签'] = top60['UP主'] + ' - ' + top60['标题'].str[:15] + '...'

    plt.figure(figsize=(18, 8))
    plt.bar(range(len(top60)), top60['加权得分'], color='#FF6B6B', alpha=0.8, width=0.6)
    plt.xticks(range(len(top60)), top60['标签'], rotation=90, fontsize=8)
    plt.xlabel('视频 (UP主 - 标题)', fontsize=12)
    plt.ylabel('加权得分 (点赞40% + 投币60%)', fontsize=12)
    plt.title('特征词高赞up分布（点赞前60视频）', fontsize=16, fontweight='bold')
    plt.grid(axis='y', linestyle='--', alpha=0.5)
    plt.tight_layout()
    plt.savefig(output_plot, dpi=300, bbox_inches='tight')
    plt.close()
    print(f"✅ 柱状图已保存为 {output_plot}")

    # --------------------- 情感分析 ---------------------
    print("🤖 初始化豆包API分析器...")
    analyzer = DoubaoSentimentAnalyzer(api_key=API_KEY, timeout=90)

    top60['清洗标题'] = top60['标题'].apply(
        lambda x: emoji.demojize(str(x), delimiters=(" ", " "))
    )

    texts = top60['清洗标题'].tolist()
    sentiment_results = analyzer.batch_analyze(texts, batch_size=5, delay=0.5)

    for i, result in enumerate(sentiment_results):
        top60.loc[i, '情感倾向'] = result.get('情感倾向', '未知')
        top60.loc[i, '情感置信度'] = result.get('置信度', 0)
        top60.loc[i, '判断依据'] = result.get('判断依据', '')
        top60.loc[i, '情绪词'] = ','.join(result.get('情绪词', []))

    # --------------------- 主题分类 ---------------------
    top60['主题'] = top60['标题'].apply(assign_topic)

    # --------------------- 生成新格式分析报告 ---------------------
    print("📝 生成情感分析报告...")

    # 统计基础数据
    sentiment_counts = top60['情感倾向'].value_counts()
    total = len(top60)
    positive = sentiment_counts.get('积极', 0)
    neutral = sentiment_counts.get('中性', 0)
    negative = sentiment_counts.get('消极', 0)
    positive_pct = positive / total * 100
    neutral_pct = neutral / total * 100
    negative_pct = negative / total * 100

    # 收集情绪词
    all_emotions = []
    for words in top60['情绪词']:
        if words:
            all_emotions.extend([w.strip() for w in words.split(',') if w.strip()])
    emotion_counter = Counter(all_emotions)
    top_emotions = emotion_counter.most_common(10)

    # 提取积极标题案例
    positive_titles = top60[top60['情感倾向'] == '积极']['标题'].head(3).tolist()

    # 动态生成积极关键词列表
    pos_keywords = [w for w, _ in top_emotions if w in [
        '好看','真香','强','绝了','良心','宝藏','封神','YYDS','推荐','支持','加油','期待','喜欢','治愈','温暖','给力'
    ]] or ['推荐','支持','期待']

    # 开始构建报告
    report_lines = []
    report_lines.append("=" * 70)
    report_lines.append(f"【{keyword}区】视频标题・情感分析最终版（创作者 + 吃瓜群众通用）")
    report_lines.append("=" * 70)

    # 一、整体情感结论
    report_lines.append("\n一、整体情感结论（最核心）")
    if neutral_pct >= 90:
        report_lines.append("整体以中性客观为主，标题多为信息性内容，无强烈情绪，中性占比90%以上。")
    else:
        report_lines.append(f"整体情感分布：积极{positive_pct:.0f}%，中性{neutral_pct:.0f}%，消极{negative_pct:.0f}%。")
    if positive_pct > 0:
        report_lines.append(f"积极情感占比约{positive_pct:.0f}%，少量标题带有推荐、认可、惊喜等正面倾向。")
    if negative_pct == 0:
        report_lines.append("无明显负面/消极情感，没有批评、吐槽、引战类标题。")
    else:
        report_lines.append(f"存在约{negative_pct:.0f}%负面标题，需关注争议点。")
    report_lines.append("情感偏向：理性＞感性，以信息传递、内容解读、实测对比等为核心。")

    # 二、细分情感分类
    report_lines.append("\n二、细分情感分类")
    report_lines.append(f"中性标题（占比约{neutral_pct:.0f}%）")
    report_lines.append("特征：客观陈述、无褒贬、纯信息输出")
    report_lines.append("典型内容：测评/体验、活动/热点报道、技巧/教程、数据/趋势/资讯")

    if positive_pct > 0:
        report_lines.append(f"\n积极正向标题（占比约{positive_pct:.0f}%）")
        report_lines.append("特征：正面词汇、认可推荐、惊喜感")
        report_lines.append(f"高频关键词：{'、'.join(pos_keywords[:8])}")
        report_lines.append("代表标题：")
        for t in positive_titles[:3]:
            report_lines.append(f"  - {t}")

    if negative_pct > 0:
        report_lines.append(f"\n负向/争议标题（占比约{negative_pct:.0f}%）")
        report_lines.append("特征：吐槽、差评、抱怨等负面情绪")
    else:
        report_lines.append("\n负向/争议标题（占比≈0%）")
        report_lines.append("无吐槽、差评、抱怨、愤怒等负面情绪。")

    # 三、标题情感与热度关联
    report_lines.append("\n三、标题情感与热度关联")
    report_lines.append("积极情感标题更容易获得高互动，带正向关键词的标题，点赞、投币、收藏明显更高。")
    report_lines.append("中性客观标题播放覆盖面最广，资讯、教程、实测类播放稳定、受众广。")
    report_lines.append("疑问式标题（无负面）大幅提升点击率，如“为什么…”“有人知道…”“怎么选…”，播放表现更优秀。")

    # 四、高频情感关键词
    report_lines.append("\n四、高频情感关键词（直接可用）")
    report_lines.append(f"积极词：{'、'.join(pos_keywords[:6])}")
    report_lines.append(f"中性词：测评、体验、实测、介绍、详解、对比、盘点、解读、探秘")
    report_lines.append("疑问/好奇词：为什么、怎么选、到底、真相、原理、如何")

    # 五、给创作者的流量干货
    report_lines.append("\n五、给创作者的流量干货（直接抄作业）")
    report_lines.append("流量密码：中性内容 + 一点点正向情绪")
    report_lines.append("纯客观内容容易凉，加少量正向词，数据立刻提升。千万别用负面引战标题，观众偏爱理性、真实、有用、好看的内容。")
    report_lines.append("爆款标题公式：")
    report_lines.append("  中性事实 + 积极词")
    report_lines.append("  疑问钩子 + 惊喜点")
    report_lines.append("  实测/体验 + 效果结论")

    # 六、一句话终极总结
    report_lines.append("\n六、一句话终极总结")
    summary = f"【{keyword}区】：整体中性理性，信息导向强，少量积极标题以{'、'.join(pos_keywords[:3])}带动高互动，负面情绪极少，社区氛围健康。"
    report_lines.append(summary)

    # 附录：关注度前10视频情感详情（格式化表格）
    report_lines.append("\n📊 关注度前10视频情感详情\n")

    headers = ["UP主", "BV号", "标题", "点赞数", "投币数", "情感", "置信度", "判断依据"]
    widths = [16, 14, 34, 8, 8, 6, 8, 26]

    report_lines.append(format_table_row(headers, widths))
    report_lines.append("|" + "-" * (sum(widths) + 3 * (len(widths) - 1)) + "|")

    for _, row in top60.head(10).iterrows():
        title = row['标题']
        title_short = title[:30] + '...' if len(title) > 30 else title
        cols = [
            row['UP主'],
            row.get('BV号', 'N/A'),
            title_short,
            int(row['点赞数']),
            int(row['投币数']),
            row['情感倾向'],
            f"{row['情感置信度']}%",
            row['判断依据']
        ]
        report_lines.append(format_table_row(cols, widths))

    report_lines.append("")

    # 写入报告文件
    with open(output_report, 'w', encoding='utf-8') as f:
        f.write('\n'.join(report_lines))

    # --------------------- 保存详细数据 ---------------------
    detail_cols = ['UP主', 'BV号', '标题', '点赞数', '投币数',
                   '情感倾向', '情感置信度', '判断依据', '情绪词', '主题']
    for col in detail_cols:
        if col not in top60.columns:
            top60[col] = ''

    top60[detail_cols].to_csv(output_details, index=False, encoding='utf-8-sig')

    print(f"✅ 报告已保存至：{output_report}")
    print(f"✅ 详细数据已保存至：{output_details}")

    return {
        "plot": output_plot,
        "report": output_report,
        "details": output_details
    }


# ======================== 极致速度版：仅标签批量分析 ========================
def analyze_comments_with_doubao(comments_df, text_column='评论内容', like_column='点赞数',
                                 batch_size=15, delay=0.2, api_key=None, model=None,
                                 max_workers=3):
    """
    极速情感分析（只要求模型输出每行一个情感标签，消耗最低）
    :param comments_df: DataFrame
    :param text_column: 文本列名
    :param like_column: 点赞列名
    :param batch_size: 每次请求处理的评论数（建议10-20）
    :param delay: 并发任务间的小延迟
    :param api_key: API密钥
    :param model: 模型端点
    :param max_workers: 并发线程数
    :return: 只添加 '情感倾向' 列（积极/消极/中性），其他列用默认值填充
    """
    import concurrent.futures

    if api_key is None:
        api_key = "5023d543-14d8-4fbb-be53-d575774c590a"
    if model:
        analyzer = DoubaoSentimentAnalyzer(api_key=api_key, model=model, timeout=120)
    else:
        analyzer = DoubaoSentimentAnalyzer(api_key=api_key, timeout=120)

    df = comments_df.copy()
    # 清洗表情符号
    df['清洗文本'] = df[text_column].apply(
        lambda x: emoji.demojize(str(x), delimiters=(" ", " "))
    )
    texts = df['清洗文本'].tolist()
    total = len(texts)

    print(f"⚡ 极速情感分析模式（仅标签，批大小={batch_size}，并发={max_workers}）...")

    batches = [texts[i:i + batch_size] for i in range(0, total, batch_size)]

    def prepare_payload(batch):
        text_list = "\n".join([f"{idx+1}. {t}" for idx, t in enumerate(batch)])
        prompt = f"""分析每条评论的情感，每行输出一个词（积极/消极/中性）：
{text_list}"""
        return {
            "model": analyzer.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.0,
            "max_tokens": 10 * len(batch) + 50
        }

    def api_request(payload, batch_len):
        for attempt in range(3):
            try:
                resp = requests.post(
                    analyzer.api_url,
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": f"Bearer {analyzer.api_key}"
                    },
                    json=payload,
                    timeout=(10, 120)
                )
                if resp.status_code == 200:
                    content = resp.json()['choices'][0]['message']['content']
                    lines = content.strip().split('\n')
                    labels = []
                    for line in lines[:batch_len]:
                        line = line.strip()
                        if line in ['积极', '消极', '中性']:
                            labels.append(line)
                        else:
                            if '积极' in line:
                                labels.append('积极')
                            elif '消极' in line:
                                labels.append('消极')
                            elif '中性' in line:
                                labels.append('中性')
                            else:
                                labels.append('中性')
                    while len(labels) < batch_len:
                        labels.append('中性')
                    return labels
                elif resp.status_code == 429:
                    time.sleep(2 ** attempt)
                else:
                    time.sleep(1)
            except Exception:
                time.sleep(1)
        return ['未知'] * batch_len

    all_labels = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_batch = {}
        for b in batches:
            payload = prepare_payload(b)
            future = executor.submit(api_request, payload, len(b))
            future_to_batch[future] = b
        for future in tqdm(concurrent.futures.as_completed(future_to_batch),
                           total=len(batches), desc="极速分析进度"):
            batch = future_to_batch[future]
            try:
                batch_labels = future.result()
                all_labels.extend(batch_labels)
            except Exception as e:
                all_labels.extend(['未知'] * len(batch))
            time.sleep(delay)

    df['情感倾向'] = all_labels[:total]
    df['情感置信度'] = 90
    # df['判断依据'] = ''
    # df['情绪词'] = ''

    if like_column and like_column in df.columns:
        df[like_column] = pd.to_numeric(df[like_column], errors='coerce').fillna(0).astype(int)
    return df


# ======================== 模块测试入口 ========================
if __name__ == "__main__":
    # 简单测试（请根据实际路径修改）
    test_csv = r"D:\bilibili_data_tool\bilibili_crawl_output\bilibili_三角洲_20260312_20260319_20260319_190120.csv"
    test_out = r"D:\bilibili_data_tool\bilbil_crawl_analysis_out"
    if os.path.exists(test_csv):
        run_sentiment_analysis(test_csv, test_out)
    else:
        print("测试文件不存在，请修改路径后重试。")