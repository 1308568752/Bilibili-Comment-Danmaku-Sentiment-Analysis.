# bilibili_danmu_wordcloud.py (积极词云展示增强版)
# -*- coding: utf-8 -*-
import re
import pandas as pd
import jieba
import jieba.posseg as psg
import matplotlib.pyplot as plt
from wordcloud import WordCloud
from sklearn.feature_extraction.text import TfidfVectorizer
import numpy as np

# ================== B站弹幕情感词典 (扩充积极) ==================
DANMU_POSITIVE = {
    '哈哈','哈哈哈','hhh','笑死','搞笑','有趣','可爱','好看','厉害','棒','赞','牛',
    '绝了','妙','爽','良心','真香','神作','名场面','前方高能','高能','经费燃烧',
    '泪目','感动','致敬','yyds','好家伙','不愧是你','梦幻联动','双厨狂喜',
    '爷青回','有生之年','再来亿遍','打卡成功','完结撒花','辛苦了','支持',
    '粉了','爱了','好活','整活','肝帝','经典','奇迹','666','太强了',
    '这波','丝滑','流畅','舒服','治愈','漂亮','好听','帅','老公','老婆',
    '前方','高能','注意','空降','来了','报道','合影',
    '好可爱','好萌','磕到了','好受哦','强！','Niiiiice','[ohh]','[星星眼]',
    '还在go','好耶','文艺','高级','牛逼','小肥手','来了','第一',
    # 新增情感/行为用词
    '表白','开心','高兴','兴奋','满足','激动','欣慰','快乐','幸福','甜蜜','浪漫','心动',
    '爱了','太好看了','太棒了','完美','精彩','感人','哭了','落泪','值得',
    '美好','暖心','贴心','善良','温柔','优秀','大神','膜拜','羡慕',
}

DANMU_NEGATIVE = {
    '？？','？？？','什么鬼','看不懂','乱','离谱','无语','吐了','救命',
    '血压','脑溢血','麻了','蚌埠住了','破防','绷不住了','尴尬','抠脚','脚趾扣地',
    '太尬了','抠出三室一厅','吓人','渗人','精神污染','开幕雷击','心脏骤停',
    '阴间','催眠','助眠','退钱','浪费时间','快进','跳过','弃了','不看了',
    '音画不同步','渣画质','卡成ppt','掉帧','字幕错误','翻译离谱',
    '广告','恰烂饭','低创','抄袭','蹭热度','标题党','没意思','无聊',
    '就这','拉胯','摆烂','鸽了','咕咕','还不更','更新慢','拖延',
    '逊啦','有、恐怖','阴暗地爬行','烂尾','一坨','拉完了','做拉了','丑女座',
    '圣母','黑婊','LGBTQ','担心','失望','烂活','太刀了','寄','害怕'
}

DANMU_STOPWORDS = {
    '哈哈','哈哈哈','哈','啊','哦','呃','了','的','是','我','你','他','她','它',
    '也','就','这','那','吗','吧','呢','还有','觉得','感觉','可能','应该',
    '其实','所以','但是','不过','然后','虽然','如果','因为','总是','有点',
    '真的','确实','太','很','非常','比较','有点','没有','什么','可以','不是',
    '就是','一个','时候','已经','还是','这个','那个','这些','那些',
    '打卡','空降','前排','后排','沙发','板凳','地板','第一','第二','第三',
    '来了','报道','路过','围观','合影','留名','时间','日期','今天','昨天',
    '分钟','小时','秒','刚才','刚刚','之前','之后','现在','以前','以后'
}

def auto_clean_danmu(df):
    if 'raw_text' not in df.columns:
        print("错误：Excel文件中缺少'raw_text'列")
        return df
    df = df.dropna(subset=['raw_text'])
    df = df[~df['raw_text'].str.contains(r'^[\.\?。！!？,\s]+$', na=False)]
    patterns = [
        r'空降\d+[:：]?\d+',
        r'^[0-9a-zA-Z\s]+$',
        r'^\.{3,}$',
        r'点击.*继续|屏蔽.*关键词|回复：|转发',
        r'@\w+',
        r'#.+#',
        r'回复 @\w+:',
        r'^\d+$',
        r'^\d{1,2}:\d{2}$',
        r'^\d+楼$',
        r'^(第一|第二|第三|前排|后排|沙发|板凳|地板|地下室)$',
        r'^打卡$',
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

def generate_danmu_wordcloud_from_df(df, text_col='cleaned', sentiment_col=None,
                                     output_path='danmu_wordcloud.png', title='弹幕词云图',
                                     width=1200, height=600, enhance_emotional=True):
    if 'cleaned' not in df.columns:
        df_copy = auto_clean_danmu(df.rename(columns={text_col: 'raw_text'}))
    else:
        df_copy = df.copy()
    if len(df_copy) == 0:
        print("❌ 清洗后无弹幕数据，无法生成词云")
        return None

    def build_wordcloud(sub_df):
        all_text = " ".join(sub_df['cleaned'].astype(str))
        words_gen = psg.cut(all_text)
        word_counts = {}
        for pair in words_gen:
            word = pair.word
            flag = pair.flag
            if (word not in DANMU_STOPWORDS and len(word) > 1
                and flag in ['n', 'v', 'a', 'l', 'ad', 'vd', 'an']
                and not re.match(r'^\d+$', word)):
                word_counts[word] = word_counts.get(word, 0) + 1
        if not word_counts:
            return None
        if enhance_emotional and sentiment_col:
            sent_val = sub_df[sentiment_col].iloc[0] if len(sub_df) > 0 else ''
            if sent_val == '积极':
                # 保留情感词 + 部分高频非情感词丰富展示
                pos_words = {w: c for w, c in word_counts.items() if w in DANMU_POSITIVE}
                others = {w: c for w, c in word_counts.items() if w not in DANMU_POSITIVE}
                sorted_others = sorted(others.items(), key=lambda x: x[1], reverse=True)[:30]
                other_words = dict(sorted_others)
                word_counts = {}
                word_counts.update(pos_words)
                word_counts.update(other_words)
            elif sent_val == '消极':
                allowed = DANMU_NEGATIVE
                filtered = {w: c for w, c in word_counts.items() if w in allowed}
                if len(filtered) < 15:
                    print(f"⚠️ {sent_val}情感有效词不足，展示高频词汇作为参考。")
                    word_counts = dict(sorted(word_counts.items(), key=lambda x: x[1], reverse=True)[:30])
                else:
                    word_counts = filtered
            # 中性或其他不做处理
        if len(word_counts) > 50:
            try:
                vectorizer = TfidfVectorizer()
                tfidf_matrix = vectorizer.fit_transform([" ".join(word_counts.keys())])
                weights = dict(zip(vectorizer.get_feature_names_out(),
                                   tfidf_matrix.sum(axis=0).tolist()[0]))
                word_counts = {w: word_counts[w] * weights.get(w, 1) for w in word_counts}
            except:
                pass
        wc = WordCloud(
            font_path='simhei.ttf', width=width, height=height,
            background_color='white', colormap='viridis',
            prefer_horizontal=0.8, relative_scaling=0.5,
            min_font_size=2,          # 更小字号
            max_words=400             # 展示更多词
        )
        return wc.generate_from_frequencies(word_counts)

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
            wc = build_wordcloud(sub_df)
            if wc is None:
                ax.text(0.5, 0.5, '无有效情感词', ha='center', va='center', fontsize=14)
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
        wc = build_wordcloud(df_copy)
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

def filter_by_time(df, time_column='abs_time'):
    if time_column not in df.columns:
        print(f"警告: 数据中未找到'{time_column}'列，将跳过时间筛选")
        return df, False
    print("数据中的时间格式示例:")
    print(df[time_column].iloc[0] if len(df) > 0 else "无数据")
    time_filter_choice = input("是否要根据时间筛选数据？(y/n): ").strip().lower()
    if time_filter_choice != 'y':
        return df, False
    print("\n请输入时间范围(支持多种格式: 2025-03-29 00:00:00 或 2025/3/29 0:00:46)")
    start_time_input = input("请输入起始时间: ").strip()
    end_time_input = input("请输入结束时间: ").strip()
    try:
        df[time_column] = pd.to_datetime(df[time_column], errors='coerce')
        start_time = pd.to_datetime(start_time_input)
        end_time = pd.to_datetime(end_time_input)
        if pd.isna(start_time) or pd.isna(end_time):
            print("错误: 时间格式解析失败，请检查输入格式")
            return df, False
        original_count = len(df)
        time_mask = (df[time_column] >= start_time) & (df[time_column] <= end_time)
        df = df[time_mask]
        filtered_count = len(df)
        print(f"时间筛选后数据: {filtered_count}条 (筛选前: {original_count}条)")
        if filtered_count == 0:
            print("警告: 时间筛选后无数据")
        return df, True
    except Exception as e:
        print(f"时间筛选过程中发生错误: {str(e)}")
        return df, False

if __name__ == "__main__":
    file_path = input("请输入Excel文件路径: ").strip()
    try:
        df = pd.read_excel(file_path)
        print(f"成功读取文件: {len(df)}条记录")
    except Exception as e:
        print(f"读取文件失败: {str(e)}")
        exit()
    df, time_filter_applied = filter_by_time(df, 'abs_time')
    time_suffix = "_时间筛选" if time_filter_applied else ""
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
                print("警告: 筛选后无数据，程序退出")
                exit()
    cleaned_df = auto_clean_danmu(df)
    print(f"清洗后数据: {len(cleaned_df)}条")
    if len(cleaned_df) > 0:
        output_filename = f'弹幕词云{time_suffix}{sentiment_suffix}.png'
        generate_danmu_wordcloud_from_df(
            cleaned_df, text_col='cleaned', sentiment_col='final_sentiment' if 'final_sentiment' in cleaned_df.columns else None,
            output_path=output_filename, title='弹幕词云图'
        )
        output_data_filename = f'清洗后的弹幕数据{time_suffix}{sentiment_suffix}.xlsx'
        cleaned_df.to_excel(output_data_filename, index=False)
        print(f"清洗后的数据已保存为 '{output_data_filename}'")
    else:
        print("警告: 清洗后无数据可用，无法生成词云")