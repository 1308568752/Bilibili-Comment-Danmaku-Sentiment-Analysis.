# sentiment_analysis.py (HuggingFace 版本，支持文件列表和弹幕清洗)
import os

# 设置镜像源和屏蔽后台线程（必须在导入 transformers 前设置）
os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'
os.environ['HF_HUB_DISABLE_CONVERSION_THREAD'] = '1'  # 关闭自动转换线程，避免403错误

import pandas as pd
from pathlib import Path
import jieba
from collections import Counter
from transformers import pipeline

# 设置 HuggingFace 缓存目录为英文路径（推荐）
os.environ['HF_HOME'] = r'D:\bilibili_data_tool\huggingface_cache'
os.makedirs(r'D:\bilibili_data_tool\huggingface_cache', exist_ok=True)

_sentiment_analyzer = None

def get_analyzer():
    global _sentiment_analyzer
    if _sentiment_analyzer is None:
        print("正在加载情感分析模型（首次运行会下载模型，请稍候）...")
        _sentiment_analyzer = pipeline(
            "sentiment-analysis",
            model="IDEA-CCNL/Erlangshen-Roberta-110M-Sentiment",
            tokenizer="IDEA-CCNL/Erlangshen-Roberta-110M-Sentiment",
            device=-1  # 使用 CPU
        )
        print("模型加载完成！")
    return _sentiment_analyzer

def read_excel_or_csv(file_path, text_col, like_col=None, extract_text=False):
    """
    统一读取 Excel 或 CSV 文件，返回 DataFrame。
    如果指定 like_col，则只保留文本和点赞列。
    extract_text: 如果为 True，对文本列进行清洗（假设格式 "时间 文本"，取空格后的部分）。
    """
    try:
        if file_path.suffix == '.csv':
            df = pd.read_csv(file_path)
        else:  # .xlsx 或其他 Excel 格式
            df = pd.read_excel(file_path)
    except Exception as e:
        print(f"读取文件 {file_path.name} 出错：{e}")
        return None

    # 检查必要列是否存在
    if like_col:
        if text_col not in df.columns or like_col not in df.columns:
            print(f"警告：文件 {file_path.name} 中缺少列 '{text_col}' 或 '{like_col}'，已跳过")
            return None
        df = df[[text_col, like_col]].dropna()
        df[like_col] = pd.to_numeric(df[like_col], errors='coerce').fillna(0)
    else:
        if text_col not in df.columns:
            print(f"警告：文件 {file_path.name} 中未找到列 '{text_col}'，已跳过")
            return None
        df = df[[text_col]].dropna()

    # 如果需要清洗文本
    if extract_text:
        # 假设每行格式为 "时间 文本"，以空格分隔，取第一个空格后的所有内容
        df[text_col] = df[text_col].astype(str).apply(
            lambda x: x.split(' ', 1)[-1] if ' ' in x else x
        )

    # 去除空文本
    df = df[df[text_col].astype(str).str.strip() != '']
    return df

def read_comments_with_likes(directory, text_col, like_col, file_list=None):
    """
    读取评论文件，返回包含文本和点赞数的 DataFrame。
    如果 file_list 不为空，则只处理指定文件；否则遍历目录下所有有效文件。
    """
    all_dfs = []
    if file_list is None:
        files = Path(directory).glob("*.*")
    else:
        files = [Path(f) for f in file_list]

    for file in files:
        if file.suffix not in ['.csv', '.xlsx', '.xls']:
            continue
        if file.name.startswith('~$'):  # 跳过临时文件
            continue
        df = read_excel_or_csv(file, text_col, like_col, extract_text=False)
        if df is not None:
            all_dfs.append(df)
            print(f"从 {file.name} 读取了 {len(df)} 条有效评论")
    if all_dfs:
        return pd.concat(all_dfs, ignore_index=True)
    return pd.DataFrame(columns=[text_col, like_col])

def read_texts_from_directory(directory, text_column, file_list=None, extract_text=False):
    """
    读取弹幕文件，返回文本列表。
    如果 file_list 不为空，则只处理指定文件；否则遍历目录下所有有效文件。
    extract_text: 是否对文本进行清洗（针对弹幕时间列）。
    """
    texts = []
    if file_list is None:
        files = Path(directory).glob("*.*")
    else:
        files = [Path(f) for f in file_list]

    for file in files:
        if file.suffix not in ['.csv', '.xlsx', '.xls']:
            continue
        if file.name.startswith('~$'):  # 跳过临时文件
            continue
        df = read_excel_or_csv(file, text_column, like_col=None, extract_text=extract_text)
        if df is not None:
            col_texts = df[text_column].tolist()
            texts.extend(col_texts)
            print(f"从 {file.name} 读取了 {len(col_texts)} 条文本")
    return texts

def analyze_sentiment_batch(texts, analyzer, batch_size=32):
    if not texts:
        return []
    # 添加 truncation 和 max_length 以避免长文本导致的错误
    results = analyzer(
        texts,
        batch_size=batch_size,
        truncation=True,
        max_length=512
    )
    print("\n===== 调试信息：模型原始输出（前5条） =====")
    for i, res in enumerate(results[:5]):
        print(f"  第{i+1}条: 标签={res['label']}, 置信度={res['score']:.4f}, 文本='{texts[i][:30]}...'")
    print("=========================================\n")
    
    labels = []
    for res in results:
        label = res['label']
        # 处理 LABEL_X 格式
        if label.startswith('LABEL_'):
            idx = int(label.split('_')[1])
            # 常见映射：LABEL_0 为消极，LABEL_1 为积极（根据模型不同可能相反）
            if idx == 0:
                label = 'negative'
            elif idx == 1:
                label = 'positive'
            else:
                label = 'neutral'
        elif label.lower() in ['positive', 'negative', 'neutral']:
            label = label.lower()
        else:
            label = 'neutral'

        if label == 'positive':
            labels.append('积极')
        elif label == 'negative':
            labels.append('消极')
        else:
            labels.append('中立')
    return labels

def analyze_all_texts(texts, analyzer, batch_size=32):
    all_labels = []
    total = len(texts)
    for i in range(0, total, batch_size):
        batch = texts[i:i+batch_size]
        print(f"正在分析第 {i+1} 到 {min(i+batch_size, total)} 条（共 {total} 条）...")
        labels = analyze_sentiment_batch(batch, analyzer, batch_size=len(batch))
        all_labels.extend(labels)
    return all_labels

def count_sentiments(labels):
    return {
        "积极": labels.count("积极"),
        "中立": labels.count("中立"),
        "消极": labels.count("消极")
    }

def is_friendly(counts):
    return counts["积极"] > counts["消极"]

def get_top_comments_by_likes(comments_df, text_col, like_col, top_n=8):
    if comments_df.empty:
        return pd.DataFrame()
    sorted_df = comments_df.sort_values(by=like_col, ascending=False).head(top_n)
    return sorted_df

def analyze_top_comments_sentiment(top_df, text_col, analyzer):
    texts = top_df[text_col].tolist()
    labels = analyze_sentiment_batch(texts, analyzer)
    top_df = top_df.copy()
    top_df['sentiment'] = labels
    return top_df

def generate_suggestions(top_df, text_col, like_col, based_on_positive):
    if top_df.empty:
        return "没有足够的评论数据生成建议。"
    if based_on_positive:
        filtered = top_df[top_df['sentiment'].isin(['积极', '中立'])]
        if filtered.empty:
            return "没有积极或中立评论，无法基于它们生成建议。"
        texts = filtered[text_col].tolist()
        words = []
        for t in texts:
            seg_list = jieba.lcut(t)
            words.extend([w for w in seg_list if len(w) >= 2])
        counter = Counter(words)
        top_words = [word for word, _ in counter.most_common(5)]
        suggestion = f"根据点赞量最高的评论，观众喜欢视频的“{', '.join(top_words)}”等方面。建议继续保持这些优点，并在未来视频中强化相关内容，以吸引更多观众。"
    else:
        filtered = top_df[top_df['sentiment'] == '消极']
        if filtered.empty:
            return "没有消极评论，无需改进。"
        texts = filtered[text_col].tolist()
        words = []
        for t in texts:
            seg_list = jieba.lcut(t)
            words.extend([w for w in seg_list if len(w) >= 2])
        counter = Counter(words)
        top_words = [word for word, _ in counter.most_common(5)]
        suggestion = f"根据点赞量最高的评论，观众对“{', '.join(top_words)}”等方面表示不满。建议重点改进这些方面，提升视频质量，从而增加播放量。"
    return suggestion

def analyze_danmu(danmu_dir, text_col="text", batch_size=32, file_list=None, extract_text=False):
    """仅分析弹幕，可指定文件列表和是否清洗文本"""
    analyzer = get_analyzer()
    texts = read_texts_from_directory(danmu_dir, text_col, file_list, extract_text)
    if not texts:
        print("没有找到弹幕数据")
        return
    labels = analyze_all_texts(texts, analyzer, batch_size)
    counts = count_sentiments(labels)
    friendly = is_friendly(counts)
    print("\n========== 弹幕情感分析结果 ==========")
    print(f"积极：{counts['积极']} 条")
    print(f"中立：{counts['中立']} 条")
    print(f"消极：{counts['消极']} 条")
    print(f"弹幕整体是否友善：{'是' if friendly else '否'}")

def analyze_comments(comment_dir, text_col="content", like_col="like_count", batch_size=32, file_list=None):
    """仅分析评论，可指定文件列表"""
    analyzer = get_analyzer()
    comments_df = read_comments_with_likes(comment_dir, text_col, like_col, file_list)
    if comments_df.empty:
        print("没有找到评论数据")
        return
    comment_labels = analyze_all_texts(comments_df[text_col].tolist(), analyzer, batch_size)
    comment_counts = count_sentiments(comment_labels)
    
    top_comments = get_top_comments_by_likes(comments_df, text_col, like_col, top_n=8)
    if not top_comments.empty:
        top_comments = analyze_top_comments_sentiment(top_comments, text_col, analyzer)
        pos_likes = top_comments[top_comments['sentiment'] == '积极'][like_col].sum()
        neu_likes = top_comments[top_comments['sentiment'] == '中立'][like_col].sum()
        neg_likes = top_comments[top_comments['sentiment'] == '消极'][like_col].sum()
        based_on_positive = (pos_likes + neu_likes) > neg_likes
        suggestion = generate_suggestions(top_comments, text_col, like_col, based_on_positive)
    else:
        suggestion = "没有足够的高赞评论生成建议"
    
    print("\n========== 评论情感分析结果 ==========")
    print(f"积极：{comment_counts['积极']} 条")
    print(f"中立：{comment_counts['中立']} 条")
    print(f"消极：{comment_counts['消极']} 条")
    print("\n【点赞量前8名评论详情】")
    if not top_comments.empty:
        for idx, row in top_comments.iterrows():
            content_short = row[text_col][:40] + "..." if len(row[text_col]) > 40 else row[text_col]
            print(f"  - {content_short} | 点赞：{row[like_col]} | 情感：{row['sentiment']}")
        print(f"\n【改进方案】\n{suggestion}")
    else:
        print("  无数据")

def analyze_all(comment_dir, danmu_dir, 
                comment_text_col="content", comment_like_col="like_count",
                danmu_text_col="text", batch_size=32,
                comment_file_list=None, danmu_file_list=None,
                danmu_extract_text=False):
    """分析全部，可分别为评论和弹幕指定文件列表，以及弹幕清洗选项"""
    print("\n" + "=" * 40)
    print("【弹幕分析】")
    if not danmu_dir:
        print("未指定弹幕目录，跳过弹幕分析")
    else:
        analyze_danmu(danmu_dir, danmu_text_col, batch_size, danmu_file_list, extract_text=danmu_extract_text)
    print("\n" + "=" * 40)
    print("【评论分析】")
    if not comment_dir:
        print("未指定评论目录，跳过评论分析")
    else:
        analyze_comments(comment_dir, comment_text_col, comment_like_col, batch_size, comment_file_list)

# ==================== 新增：可导入的批量分析接口 ====================
def analyze_texts_with_local_model(texts, batch_size=32):
    """
    使用本地情感模型分析文本列表，返回情感标签列表。
    :param texts: 文本字符串列表
    :param batch_size: 批处理大小
    :return: 情感标签列表（'积极'/'消极'/'中立'）
    """
    analyzer = get_analyzer()
    if not texts:
        return []
    labels = analyze_all_texts(texts, analyzer, batch_size)
    return labels

def local_sentiment_for_df(df, text_col='弹幕内容', batch_size=32):
    """
    为DataFrame中的文本列添加情感标注列。
    :param df: pandas DataFrame
    :param text_col: 文本列名
    :param batch_size: 批处理大小
    :return: 增强后的DataFrame（新增 '情感倾向' 列）
    """
    df_copy = df.copy()
    texts = df_copy[text_col].astype(str).tolist()
    print(f"正在对 {len(texts)} 条文本进行本地情感分析...")
    labels = analyze_texts_with_local_model(texts, batch_size)
    df_copy['情感倾向'] = labels
    return df_copy