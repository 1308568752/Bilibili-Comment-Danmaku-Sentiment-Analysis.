# comment_danmu_analysis.py (集成 SnowNLP 终极版)
import os, sys, re, pandas as pd, glob, warnings
warnings.filterwarnings("ignore", category=UserWarning, module="jieba")

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.append(PROJECT_ROOT)

COMMENT_DIR = os.path.join(PROJECT_ROOT, "bilibili_comment_output")
DANMU_DIR = os.path.join(PROJECT_ROOT, "bilibili_danmu_output")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "bilbil_cd_analysis_out")
COMM_TEXT_COL = "评论内容"
COMM_LIKE_COL = "点赞数"
DANMU_TEXT_COL = "弹幕内容"
DOUBAO_BATCH_SIZE = 8
DOUBAO_DELAY = 0.2
DANMU_LOCAL_BATCH = 32
ENABLE_COMMENT = True
ENABLE_DANMU = True

from analysis.doubao_analysis.doubaosentiment_analysis import analyze_comments_with_doubao
from analysis.wordcloud.bilibili.bilibili_comment_wordcloud import generate_wordcloud_from_df
from analysis.wordcloud.bilibili.bilibili_danmu_wordcloud import generate_danmu_wordcloud_from_df

# SnowNLP 导入（仅在需要时加载）
SNOWNLP_AVAILABLE = True
try:
    from snownlp import SnowNLP
    from snownlp import sentiment as sn_sentiment
    # 加载自定义词典（文件存放在项目根目录）
    if os.path.exists('bilibili_positive.txt') and os.path.exists('bilibili_negative.txt'):
        sn_sentiment.train('bilibili_negative.txt', 'bilibili_positive.txt')
        print("✅ SnowNLP 自定义词典已加载")
    else:
        print("⚠️ 未找到 bilibili_positive.txt / bilibili_negative.txt，SnowNLP 将使用默认词典")
except ImportError:
    SNOWNLP_AVAILABLE = False
    print("⚠️ SnowNLP 未安装，跳过二次校正。安装命令：pip install snownlp")

# -------------------- 辅助函数 --------------------
def select_excel_files(directory, data_type_name="文件"):
    if not os.path.isdir(directory): return pd.DataFrame(), ""
    files = [f for f in glob.glob(os.path.join(directory, "*.xlsx")) if not os.path.basename(f).startswith("~$")]
    if not files: return pd.DataFrame(), ""
    print(f"\n请选择要分析的{data_type_name}文件（多个用逗号分隔，如 1,3 或 all）：")
    for i, f in enumerate(files, 1): print(f"{i}. {os.path.basename(f)}")
    print("0. 跳过")
    while True:
        choice = input("请输入编号: ").strip()
        if choice == '0': return pd.DataFrame(), ""
        if choice.lower() == 'all': selected_files = files; break
        try:
            indices = [int(x.strip()) - 1 for x in choice.split(',')]
            selected_files = [files[i] for i in indices if 0 <= i < len(files)]
            if selected_files: break
            else: print("❌ 编号无效，请重新输入")
        except: print("❌ 输入格式错误，请重新输入")
    base_name = os.path.splitext(os.path.basename(selected_files[0]))[0] if len(selected_files) == 1 else f"{os.path.splitext(os.path.basename(selected_files[0]))[0]}_合并{len(selected_files)}"
    dfs = []
    for f in selected_files:
        try:
            df = pd.read_excel(f)
            dfs.append(df)
            print(f"  已读取: {os.path.basename(f)} ({len(df)}条)")
        except Exception as e: print(f"  读取失败 {os.path.basename(f)}: {e}")
    return pd.concat(dfs, ignore_index=True) if dfs else pd.DataFrame(), base_name

def save_excel_with_retry(df, filepath, description="文件"):
    while True:
        try:
            df.to_excel(filepath, index=False)
            print(f"✅ 已保存: {filepath}")
            break
        except PermissionError:
            print(f"❌ 保存失败: {filepath} 可能被占用，请关闭 {description} 后按 Enter 重试...")
            input()

def preprocess_text_column(df, text_col):
    df = df.copy()
    df[text_col] = df[text_col].astype(str).str.replace('\n', ' ').str.strip()
    return df[df[text_col] != '']

# -------------------- 强规则校正（原版） --------------------
def correct_sentiment_labels(df, text_col, sentiment_col='情感倾向'):
    STRONG_POSITIVE = {
        '喜欢','爱','可爱','好看','厉害','棒','赞','牛','绝了','妙','爽','给力','良心','真香',
        '笑死','哈哈哈','hhh','神作','支持','加油','期待','鼓励','感动','开心','欢乐','快乐',
        '温馨','治愈','搞笑','有趣','推荐','关注','三连','投币','收藏','赞一个','硬币','点赞',
        '梦幻联动','双厨狂喜','爷青回','再来亿遍','高能','经费燃烧','永远的神','yyds','不愧是你',
        '见证历史','合影留念','名场面','前方高能','DNA动了','完结撒花','催更','下一集','有生之年',
        '好可爱','好萌','磕到了','好受哦','强！','Niiiiice','小肥手','[ohh]','[星星眼]','666',
        '还在go','好耶','文艺','高级','牛逼','来了','第一'
    }
    STRONG_NEGATIVE = {
        '讨厌','恶心','反感','无语','无聊','垃圾','差评','失望','烂','坑','糊弄','难看',
        '破防','蚌埠住了','离谱','烦','惨','吐了','看不懂','乱','什么鬼','就这','取关','点踩',
        '血压','脑溢血','迷惑','害怕','担心','尴尬','怪','吓人','太刀了','寄','麻了',
        '水视频','摆烂','敷衍','划水','拉胯','没意思','浪费时间','骗硬币','踩一脚',
        '更新慢','还不更','鸽了','咕咕','拖延','周更变月更','年更','拖更','断更',
        '烂活','整烂活','就这？','？？？','高血压','绷不住了','逊啦','有、恐怖',
        '阴暗地爬行','烂尾','一坨','拉完了','做拉了','丑女座','圣母','黑婊','LGBTQ',
        '担心','失望','烂活','太刀了','寄','害怕','不更新','更新慢','为什么不更新'
    }
    corrected = 0
    for idx, row in df.iterrows():
        text = str(row[text_col])
        cur_sent = row.get(sentiment_col, '')
        if re.fullmatch(r'[哈呵嘿啊嗯哦嗷呜]+[!！~]*', text):
            if cur_sent != '积极': df.at[idx, sentiment_col] = '积极'; corrected += 1
            continue
        if re.fullmatch(r'[6１]+', text):
            if cur_sent != '积极': df.at[idx, sentiment_col] = '积极'; corrected += 1
            continue
        if text.strip() == '？？？' or text.strip() == '？':
            if cur_sent != '消极': df.at[idx, sentiment_col] = '消极'; corrected += 1
            continue
        pos_hits = any(w in text for w in STRONG_POSITIVE)
        neg_hits = any(w in text for w in STRONG_NEGATIVE)
        if cur_sent == '消极' and pos_hits and not neg_hits:
            df.at[idx, sentiment_col] = '中性'; corrected += 1
    if corrected: print(f"🔧 强规则校正：修正了 {corrected} 条。")
    return df

# -------------------- SnowNLP 二次校正 --------------------
def snownlp_correct(df, text_col, sentiment_col='情感倾向'):
    if not SNOWNLP_AVAILABLE:
        return df
    corrected = 0
    for idx, row in df.iterrows():
        text = str(row[text_col])
        cur_sent = row.get(sentiment_col, '')
        if cur_sent not in ['积极', '消极']:
            continue
        try:
            score = SnowNLP(text).sentiments  # 0~1，积极倾向
        except:
            continue
        # 极端矛盾才修正（保守策略）
        if cur_sent == '消极' and score > 0.85:
            df.at[idx, sentiment_col] = '中性'
            corrected += 1
        elif cur_sent == '积极' and score < 0.15:
            df.at[idx, sentiment_col] = '中性'
            corrected += 1
    if corrected:
        print(f"❄️ SnowNLP 二次校正：修正了 {corrected} 条。")
    return df

# -------------------- 分析流程 --------------------
def analyze_comments():
    print("\n" + "=" * 60)
    print("📝 评论情感分析（豆包API）")
    print("=" * 60)
    df_comment, base_name = select_excel_files(COMMENT_DIR, "评论")
    if df_comment.empty: return
    df_comment = preprocess_text_column(df_comment, COMM_TEXT_COL)
    print(f"有效评论数: {len(df_comment)}")
    df_comment = analyze_comments_with_doubao(
        comments_df=df_comment, text_column=COMM_TEXT_COL, like_column=COMM_LIKE_COL,
        batch_size=DOUBAO_BATCH_SIZE, delay=DOUBAO_DELAY, max_workers=3
    )
    df_comment = correct_sentiment_labels(df_comment, COMM_TEXT_COL)
    df_comment = snownlp_correct(df_comment, COMM_TEXT_COL)          # ← SnowNLP
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    sentiment_file = os.path.join(OUTPUT_DIR, f"{base_name}_情感标注.xlsx")
    save_excel_with_retry(df_comment, sentiment_file, "情感标注文件")
    df_valid = df_comment[df_comment['情感倾向'].isin(['积极', '消极', '中立'])]
    if len(df_valid) < 10:
        print("⚠️ 有效情感评论较少，跳过词云。"); return
    df_vis = df_valid.copy()
    df_vis['cleaned'] = df_vis[COMM_TEXT_COL]
    wc_path = os.path.join(OUTPUT_DIR, f"{base_name}_词云.png")
    generate_wordcloud_from_df(
        df_vis, text_col='cleaned', like_col=COMM_LIKE_COL, sentiment_col='情感倾向',
        output_path=wc_path, title=f'{base_name} 词云'
    )
    print(f"✅ 词云已保存: {wc_path}")

def analyze_danmu():
    print("\n" + "=" * 60)
    print("💬 弹幕情感分析（本地模型）")
    print("=" * 60)
    try:
        from analysis.sentiment_analysis.sentiment_analysis import local_sentiment_for_df
    except MemoryError:
        print("❌ 内存不足，无法加载本地模型。"); return
    except Exception as e:
        print(f"❌ 加载本地模型失败：{e}"); return
    df_danmu, base_name = select_excel_files(DANMU_DIR, "弹幕")
    if df_danmu.empty: return
    df_danmu = preprocess_text_column(df_danmu, DANMU_TEXT_COL)
    df_danmu = df_danmu[df_danmu[DANMU_TEXT_COL].str.len() >= 3]
    print(f"有效弹幕数: {len(df_danmu)}")
    df_danmu = local_sentiment_for_df(df_danmu, text_col=DANMU_TEXT_COL, batch_size=DANMU_LOCAL_BATCH)
    df_danmu = correct_sentiment_labels(df_danmu, DANMU_TEXT_COL)
    df_danmu = snownlp_correct(df_danmu, DANMU_TEXT_COL)            # ← SnowNLP
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    danmu_file = os.path.join(OUTPUT_DIR, f"{base_name}_情感标注.xlsx")
    save_excel_with_retry(df_danmu, danmu_file, "情感标注文件")
    df_valid = df_danmu[df_danmu['情感倾向'].isin(['积极', '消极', '中立'])]
    if len(df_valid) < 10:
        print("⚠️ 有效情感弹幕较少，跳过词云。"); return
    df_vis = df_valid.copy()
    df_vis['cleaned'] = df_vis[DANMU_TEXT_COL]
    wc_path = os.path.join(OUTPUT_DIR, f"{base_name}_词云.png")
    generate_danmu_wordcloud_from_df(
        df_vis, text_col='cleaned', sentiment_col='情感倾向',
        output_path=wc_path, title=f'{base_name} 词云'
    )
    print(f"✅ 词云已保存: {wc_path}")

def main():
    print("📂 评论与弹幕联动分析")
    if ENABLE_COMMENT: analyze_comments()
    else: print("⚠️ 评论分析已关闭。")
    if ENABLE_DANMU: analyze_danmu()
    else: print("⚠️ 弹幕分析已关闭。")
    print("\n🎉 全部完成！输出文件位于:", OUTPUT_DIR)

if __name__ == "__main__":
    main()