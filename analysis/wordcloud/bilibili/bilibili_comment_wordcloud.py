# bilibili_comment_wordcloud.py (积极词云展示增强版)
# -*- coding: utf-8 -*-
import re
import pandas as pd
import jieba
import jieba.posseg as psg
import matplotlib.pyplot as plt
from wordcloud import WordCloud
from sklearn.feature_extraction.text import TfidfVectorizer
import numpy as np

# ================== B站评论情感词典 (扩充积极词) ==================
POSITIVE_LEXICON = {
    '喜欢','爱','可爱','好看','厉害','棒','赞','牛','绝了','妙','爽','给力','良心','真香',
    '笑死','哈哈哈','hhh','神作','质量','高能','经费燃烧','硬币','三连','已三连','关注','推荐',
    '泪目','感动','致敬','经典','永远的神','yyds','好家伙','不愧是你','妙啊','爱了爱了',
    '见证历史','合影留念','名场面','前方高能','DNA动了','爷青回','梦幻联动','双厨狂喜',
    '支持','加油','期待','鼓励','辛苦了','投币','收藏','赞一个','来了来了','再来亿遍',
    '催更','下一集','有生之年','完结撒花','感谢','唱歌','全员','阵容','豪华',
    '好听','好看','真棒','优秀','精彩','牛逼','肝帝','辛苦了','好活','整活',
    '高质量','有生之年','周更','日更','高产','良心','up主努力','进步','细节','走心',
    '正能量','治愈','温暖','快乐','舒服','惊喜','宝藏','发现','宝藏up','粉了粉了',
    '好可爱','好萌','磕到了','好受哦','强！','Niiiiice','小肥手','[ohh]','[星星眼]','666',
    '还在go','好耶','文艺','高级','牛逼','来了','第一',
    # ---- 新增基本情感用词 ----
    '表白','开心','高兴','兴奋','满足','感动','激动','欣慰','爽快','舒适',
    '快乐','幸福','甜蜜','浪漫','心动','爱了','磕到了','太棒了','完美',
    '精彩','感人','哭了','落泪','值得','珍藏','享受','陶醉','沉醉',
    '美好','暖心','贴心','善良','温柔','优秀','杰出','卓越','天才',
    '大神','膜拜','佩服','羡慕','嫉妒','恨','（褒义）',
}

NEGATIVE_LEXICON = {
    '讨厌','恶心','反感','无语','无聊','垃圾','差评','失望','烂','坑','糊弄','难看',
    '破防','蚌埠住了','离谱','烦','惨','吐了','看不懂','乱','什么鬼','就这','取关','点踩',
    '血压','脑溢血','迷惑','害怕','担心','尴尬','怪','吓人','太刀了','寄','麻了',
    '水视频','摆烂','敷衍','划水','拉胯','没意思','浪费时间','骗硬币','踩一脚',
    '更新慢','还不更','鸽了','咕咕','拖延','周更变月更','年更','拖更','断更',
    '烂活','整烂活','就这？','？？？','高血压','绷不住了','逊啦','有、恐怖',
    '阴暗地爬行','烂尾','一坨','拉完了','做拉了','丑女座','圣母','黑婊','LGBTQ',
    '担心','失望','烂活','太刀了','寄','害怕','不更新','更新慢','为什么不更新'
}

TOPIC_LEXICON = {
    '狗头','doge','笑哭','捂脸','擦汗','叹气','滑稽','吃瓜','嗑瓜子','打卡','空降',
    '封面','标题','简介','up主','建议','推荐','了解','知识','科普','教程','分享',
    '直播','录播','录屏','素材','音效','特效','bgm','配乐','配音','声优',
    '字幕','画质','画风','建模','渲染','帧数','掉帧','卡顿','加载','缓存','进度条',
    '手机','电脑','游戏','生活','日常','vlog','搞笑','挑战','测评','开箱','体验',
}

BILIBILI_STOPWORDS = {
    "哈哈", "哈哈哈", "哈哈哈哈", "哈", "啊", "哦", "呃", "了", "的", "是", "回复", "这个", "那个",
    "视频", "一个", "没有", "什么", "可以", "不是", "就是", "我", "你", "他", "她", "它",
    "也", "就", "这", "那", "吗", "吧", "呢", "还有", "觉得", "感觉", "可能", "应该",
    "其实", "所以", "但是", "不过", "然后", "虽然", "如果", "因为", "总是", "有点",
    "真的", "确实", "不错", "还行", "好看", "不好", "太", "很", "非常", "比较",
    "bilibili", "哔哩哔哩", "B站", "up", "up主", "视频", "简介", "封面", "置顶", "评论", "弹幕",
    "前排", "第一", "第二", "来了", "打卡", "空降", "路过", "围观", "留名", "合影",
    "时间", "日期", "今天", "昨天", "明天", "最近", "以前", "之后", "之前"
}

# ================== 1. 自动化清洗模块 ==================
def auto_clean_comments(df):
    if 'raw_text' not in df.columns:
        print("错误：Excel文件中缺少'raw_text'列")
        return df
    df = df.dropna(subset=['raw_text'])
    df = df[~df['raw_text'].str.contains(r'^[\.\?。！!？,\s]+$', na=False)]
    patterns = [
        r'空降\d+[:：]?\d+',
        r'^[0-9a-zA-Z\s]+$',
        r'^\.{3,}$',
        r'^[\.\?。！!？,\s]+$',
        r'点击.*继续|屏蔽.*关键词|回复：|转发',
        r'@\w+',
        r'#.+#',
        r'回复 @\w+:',
        r'^\d+楼',
        r'^\d{1,2}:\d{2}',
        r'^(第一|第二|第三|前排|后排|沙发|板凳|地板|地下室)$',
        r'^[\.!。！\s]*$',
    ]
    for p in patterns:
        df = df[~df['raw_text'].str.contains(p, na=False)]
    df['cleaned'] = df['raw_text'].apply(
        lambda x: re.sub(r'[【】｛｝［］()（）&%$#@^~`=|\\,./;\':\"\[\]<>{}]', ' ', str(x))
    )
    df['cleaned'] = df['cleaned'].str.replace(r'[^\w\s!,?？！。.\u4e00-\u9fff]', '', regex=True)
    df['cleaned'] = df['cleaned'].str.strip()
    df = df[df['cleaned'].str.len() >= 2]
    return df

# ================== 2. 词云生成模块（积极放开） ==================
def generate_weighted_comment_wordcloud(df, enhance_sentiment=None, boost_factor=2.0, max_topic_words=15):
    word_weights = {}
    for _, row in df.iterrows():
        text = str(row['cleaned'])
        like_count = row.get('like_count', 1)
        words_gen = psg.cut(text)
        for pair in words_gen:
            word = pair.word
            flag = pair.flag
            if (word not in BILIBILI_STOPWORDS and len(word) > 1 and
                flag in ['n', 'v', 'a', 'l', 'ad', 'vd', 'an'] and
                not re.match(r'^\d+$', word)):
                weight = 1 * (like_count + 1)
                word_weights[word] = word_weights.get(word, 0) + weight

    if not word_weights:
        print("警告：未找到有效词汇，无法生成词云。")
        return None

    if enhance_sentiment == '积极':
        # 提取情感词
        pos_words = {w: v for w, v in word_weights.items() if w in POSITIVE_LEXICON}
        # 放宽主题词限制，展示更多相关词汇
        topic_candidates = {w: v for w, v in word_weights.items() if w in TOPIC_LEXICON}
        # 允许部分非情感但高频的非停用词进来，增加丰富度
        other_words = {w: v for w, v in word_weights.items() if w not in POSITIVE_LEXICON and w not in TOPIC_LEXICON}
        sorted_other = sorted(other_words.items(), key=lambda x: x[1], reverse=True)[:30]  # 取前30个高频词
        other_words = dict(sorted_other)
        # 合并：情感词 + 主题词 + 其他高频词
        new_weights = {}
        new_weights.update(pos_words)
        new_weights.update({w: v/2 for w, v in topic_candidates.items()})  # 主题词权重减半，避免喧宾夺主
        new_weights.update(other_words)
        word_weights = new_weights

    elif enhance_sentiment == '消极':
        new_weights = {w: v for w, v in word_weights.items() if w in NEGATIVE_LEXICON}
        if len(new_weights) < 15:
            print("⚠️ 消极情感词不足，展示高频词汇作为参考。")
            word_weights = dict(sorted(word_weights.items(), key=lambda x: x[1], reverse=True)[:30])
        else:
            for w in new_weights:
                new_weights[w] *= boost_factor
            word_weights = new_weights

    elif enhance_sentiment is None:
        word_weights = dict(sorted(word_weights.items(), key=lambda x: x[1], reverse=True)[:200])

    wc = WordCloud(
        font_path='simhei.ttf',
        width=1200,
        height=600,
        background_color='white',
        colormap='viridis',
        prefer_horizontal=0.8,
        relative_scaling=0.8,
        min_font_size=2,          # 更小的字号
        max_words=400             # 展示更多词汇
    )
    return wc.generate_from_frequencies(word_weights)

# (时间筛选、情感筛选、generate_wordcloud_from_df 等其余函数保持不变)
# ================== 3. 时间筛选功能 ==================
def filter_by_time(df, time_column='abs_time'):
    if time_column not in df.columns:
        print(f"警告: 数据中未找到'{time_column}'列，将跳过时间筛选")
        return df, False, ""
    print("数据中的时间格式示例:")
    print(df[time_column].iloc[0] if len(df) > 0 else "无数据")
    time_filter_choice = input("是否要根据时间筛选数据？(y/n): ").strip().lower()
    if time_filter_choice != 'y':
        return df, False, ""
    print("\n请输入时间范围(支持多种格式: 2025-03-29 00:00:00 或 2025/3/29 0:00:46)")
    start_time_input = input("请输入起始时间: ").strip()
    end_time_input = input("请输入结束时间: ").strip()
    try:
        df[time_column] = pd.to_datetime(df[time_column], errors='coerce')
        start_time = pd.to_datetime(start_time_input)
        end_time = pd.to_datetime(end_time_input)
        if pd.isna(start_time) or pd.isna(end_time):
            print("错误: 时间格式解析失败，请检查输入格式")
            return df, False, ""
        original_count = len(df)
        time_mask = (df[time_column] >= start_time) & (df[time_column] <= end_time)
        df = df[time_mask]
        filtered_count = len(df)
        print(f"时间筛选后数据: {filtered_count}条 (筛选前: {original_count}条)")
        print(f"时间范围: {start_time} 至 {end_time}")
        time_range_str = f"_{start_time.strftime('%Y%m%d')}-{end_time.strftime('%Y%m%d')}"
        if filtered_count == 0:
            print("警告: 时间筛选后无数据")
        return df, True, time_range_str
    except Exception as e:
        print(f"时间筛选过程中发生错误: {str(e)}")
        return df, False, ""

# ================== 4. 情感筛选功能 ==================
def filter_by_sentiment(df):
    sentiment_suffix = ""
    if 'final_sentiment' in df.columns:
        filter_choice = input("是否要根据情感标注筛选数据？(y/n): ").strip().lower()
        if filter_choice == 'y':
            print("可选情感标签: 积极, 中立, 消极")
            sentiment_filter = input("请输入要筛选的情感标签(多个标签用逗号分隔): ").strip()
            selected_sentiments = [s.strip() for s in sentiment_filter.split(',')]
            original_count = len(df)
            df = df[df['final_sentiment'].isin(selected_sentiments)]
            filtered_count = len(df)
            print(f"情感筛选后数据: {filtered_count}条 (筛选前: {original_count}条)")
            sentiment_suffix = f"_{'_'.join(selected_sentiments)}"
            if filtered_count == 0:
                print("警告: 筛选后无数据")
    else:
        print("警告: 数据中未找到'final_sentiment'列，将使用全部数据")
    return df, sentiment_suffix

# ================== 5. 可导入的词云生成接口 ==================
def generate_wordcloud_from_df(df, text_col='cleaned', like_col=None, sentiment_col=None,
                               output_path='comment_wordcloud.png', title='评论词云图',
                               width=1200, height=600, enhance_emotional=True):
    if 'cleaned' not in df.columns:
        df_copy = auto_clean_comments(df.rename(columns={text_col: 'raw_text'}))
    else:
        df_copy = df.copy()
    if len(df_copy) == 0:
        print("❌ 清洗后无文本数据，无法生成词云")
        return None

    if sentiment_col and sentiment_col in df_copy.columns:
        sentiments = df_copy[sentiment_col].unique()
        fig, axes = plt.subplots(1, len(sentiments), figsize=(6*len(sentiments), 6))
        if len(sentiments) == 1:
            axes = [axes]
        for ax, sent in zip(axes, sentiments):
            sub_df = df_copy[df_copy[sentiment_col] == sent]
            if len(sub_df) == 0:
                ax.text(0.5, 0.5, f'{sent}\n无数据', ha='center', va='center')
                ax.axis('off')
                continue
            if like_col and like_col in sub_df.columns:
                sub_df_renamed = sub_df.rename(columns={like_col: 'like_count'})
            else:
                sub_df_renamed = sub_df.copy()
                sub_df_renamed['like_count'] = 1
            wc = generate_weighted_comment_wordcloud(
                sub_df_renamed,
                enhance_sentiment=sent if enhance_emotional else None,
                boost_factor=2.5 if sent == '消极' else 2.0,
                max_topic_words=10
            )
            if wc is None:
                ax.text(0.5, 0.5, '无有效情感词汇', ha='center', va='center', fontsize=14)
                ax.axis('off')
            else:
                ax.imshow(wc, interpolation='bilinear')
                ax.set_title(f'{sent} ({len(sub_df)}条)', fontsize=14)
                ax.axis('off')
        plt.suptitle(title, fontsize=16)
        plt.tight_layout()
        plt.savefig(output_path, dpi=300, bbox_inches='tight')
        plt.show()
        return wc
    else:
        if like_col and like_col in df_copy.columns:
            sub_df_renamed = df_copy.rename(columns={like_col: 'like_count'})
        else:
            sub_df_renamed = df_copy.copy()
            sub_df_renamed['like_count'] = 1
        wc = generate_weighted_comment_wordcloud(sub_df_renamed, enhance_sentiment=None)
        if wc is None:
            print("❌ 无法生成词云：无有效词汇")
            return None
        plt.figure(figsize=(12, 8))
        plt.imshow(wc, interpolation='bilinear')
        plt.title(title, fontsize=16)
        plt.axis('off')
        plt.savefig(output_path, dpi=300, bbox_inches='tight')
        plt.show()
        return wc

# ================== 6. 主执行流程 ==================
if __name__ == "__main__":
    file_path = input("请输入Excel文件路径: ").strip()
    try:
        df = pd.read_excel(file_path)
        print(f"成功读取文件: {len(df)}条记录")
        print("数据列名:", df.columns.tolist())
    except Exception as e:
        print(f"读取文件失败: {str(e)}")
        exit()
    df, time_filter_applied, time_suffix = filter_by_time(df, 'abs_time')
    df, sentiment_suffix = filter_by_sentiment(df)
    cleaned_df = auto_clean_comments(df)
    print(f"清洗后数据: {len(cleaned_df)}条")
    if len(cleaned_df) > 0:
        wordcloud = generate_weighted_comment_wordcloud(cleaned_df)
        if wordcloud is not None:
            plt.figure(figsize=(14, 8))
            plt.imshow(wordcloud, interpolation='bilinear')
            plt.axis('off')
            title_parts = []
            if time_filter_applied:
                title_parts.append("时间筛选")
            if sentiment_suffix:
                title_parts.append(f"情感: {sentiment_suffix.replace('_', '')}")
            if title_parts:
                plt.title(f'B站评论关键词云图 - {" & ".join(title_parts)}')
            else:
                plt.title('B站评论关键词云图')
            filename_suffix = f"{time_suffix}{sentiment_suffix}"
            output_filename = f'B站评论词云{filename_suffix}.png'
            plt.savefig(output_filename, bbox_inches='tight', dpi=300)
            print(f"词云已保存为 '{output_filename}'")
        else:
            print("❌ 无有效词汇，词云生成失败。")
        plt.figure(figsize=(10, 1))
        plt.text(0.5, 0.5, "词云大小反映关键词重要性（词频+点赞数+情感权重）",
                 ha='center', va='center', fontsize=12)
        plt.axis('off')
        plt.savefig('词云说明.png', bbox_inches='tight')
        print("已生成词云说明图")
        output_data_filename = f'清洗后的评论数据{filename_suffix}.xlsx'
        cleaned_df.to_excel(output_data_filename, index=False)
        print(f"清洗后的数据已保存为 '{output_data_filename}'")
    else:
        print("警告: 清洗后无数据可用，无法生成词云")