# run_main.py（最终修正版）
import sys
import os
import subprocess
import time
import json
import shutil
import glob
from datetime import datetime
from pathlib import Path

# ---------- 添加项目根目录到路径（确保 analysis 包能被找到） ----------
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# ---------- 导入豆包API情感分析模块（原有功能） ----------
try:
    from analysis.doubao_analysis.doubaosentiment_analysis import run_sentiment_analysis as doubao_sentiment
    DOUBAO_AVAILABLE = True
except ImportError as e:
    DOUBAO_AVAILABLE = False
    print(f"⚠️ 豆包情感分析模块未找到: {e}")

# ---------- 导入评论弹幕联动分析模块（新增功能） ----------
CD_ANALYSIS_AVAILABLE = False
comment_danmu_analysis = None

try:
    from analysis.comment_danmu_analysis import comment_danmu_analysis
    CD_ANALYSIS_AVAILABLE = True
except ImportError as e:
    print(f"❌ 评论弹幕联动分析模块导入失败，详细错误：{e}")
    print("请检查 comment_danmu_analysis.py 文件内部是否有语法错误或缺失的依赖函数。")

# 如果导入失败，暂停让用户看到错误信息（避免后续清屏遮盖）
if not CD_ANALYSIS_AVAILABLE:
    input("\n按Enter键继续启动（评论弹幕分析功能将不可用）...")

# 添加当前目录到模块搜索路径（安全措施）
sys.path.append(os.path.dirname(os.path.abspath(__file__)))


def clear_screen():
    """清屏函数，兼容Windows和Linux/macOS"""
    os.system('cls' if os.name == 'nt' else 'clear')


def show_banner():
    """显示程序标题"""
    print("╔══════════════════════════════════════════════════════════════╗")
    print("║                    B站数据采集与分析工具                    ║")
    print("║                Bilibili Data Collection Toolkit               ║")
    print("╚══════════════════════════════════════════════════════════════╝")


def show_main_menu():
    """显示主菜单"""
    print("\n" + "=" * 60)
    print("📊 主菜单 - 请选择要执行的功能：")
    print("=" * 60)
    print("1. 📝 评论爬虫 - 抓取B站视频评论数据")
    print("2. 📈 互动数据爬虫 - 搜索并采集视频互动数据")
    print("3. 💬 弹幕爬虫 - 异步采集视频弹幕数据")
    print("4. 🔄 运行完整流程（1→2→3）")
    print("5. 📁 查看已采集的数据文件")
    print("6. 🔧 配置与设置")
    print("7. 🎯 特征词情感范围分析 - 分析高赞视频标题情感（豆包API）")
    print("8. 💬 评论与弹幕情感分析 - 豆包API+本地模型情感分析")
    print("0. 🚪 退出程序")
    print("=" * 60)


def get_project_root():
    """获取项目根目录"""
    return os.path.dirname(os.path.abspath(__file__))


def find_crawler_file(file_name, search_paths=None):
    """在多个路径中查找爬虫文件"""
    if search_paths is None:
        project_root = get_project_root()
        search_paths = [
            project_root,
            os.path.join(project_root, "platforms", "bilibili"),
            os.path.join(project_root, "utils"),
            os.path.join(project_root, "crawlers"),
        ]

    for path in search_paths:
        file_path = os.path.join(path, file_name)
        if os.path.exists(file_path):
            return file_path

    # 不区分大小写搜索
    for path in search_paths:
        if os.path.exists(path):
            for file in os.listdir(path):
                if file.lower() == file_name.lower() and file.endswith('.py'):
                    return os.path.join(path, file)
    return None


def show_current_project_structure():
    """显示项目结构"""
    project_root = get_project_root()
    print(f"\n项目根目录: {project_root}")
    print("项目结构:")
    print("-" * 40)

    def print_tree(directory, prefix=""):
        try:
            entries = os.listdir(directory)
            entries.sort()
            for i, entry in enumerate(entries):
                path = os.path.join(directory, entry)
                is_last = (i == len(entries) - 1)
                if os.path.isdir(path):
                    print(f"{prefix}{'└── ' if is_last else '├── '}📁 {entry}/")
                    extension = "    " if is_last else "│   "
                    print_tree(path, prefix + extension)
                else:
                    if entry.endswith('.py'):
                        print(f"{prefix}{'└── ' if is_last else '├── '}🐍 {entry}")
        except Exception:
            pass

    for root, dirs, files in os.walk(project_root, topdown=True):
        level = root.replace(project_root, '').count(os.sep)
        indent = ' ' * 4 * level
        if os.path.basename(root) in ['.git', '__pycache__', '.idea', '.vscode']:
            dirs[:] = []
            continue
        if level == 0:
            print(f"📦 {os.path.basename(root) or '项目根目录'}/")
        elif level == 1:
            print(f"{indent}📁 {os.path.basename(root)}/")
        if level > 1:
            dirs[:] = []
        for file in files:
            if file.endswith('.py'):
                print(f"{indent}    🐍 {file}")
        if level >= 2:
            break


def run_comments_crawler():
    """运行评论爬虫"""
    clear_screen()
    show_banner()
    print("\n" + "=" * 60)
    print("📝 启动B站评论爬虫")
    print("=" * 60)
    print("功能说明：")
    print("  - 通过BV号抓取视频的所有评论")
    print("  - 支持置顶评论、主评论、子评论")
    print("  - 导出为Excel文件，包含点赞数、时间等信息")
    print("-" * 60)

    possible_names = ["comments_crawler.py", "comment_crawler.py", "bilibili_comments.py"]
    comments_file_path = None

    for file_name in possible_names:
        file_path = find_crawler_file(file_name)
        if file_path:
            comments_file_path = file_path
            print(f"✅ 找到文件: {os.path.basename(file_path)}")
            print(f"   文件位置: {os.path.dirname(file_path)}")
            break

    if not comments_file_path:
        print("❌ 错误：找不到评论爬虫文件")
        print("\n正在搜索的文件名:", ", ".join(possible_names))
        show_current_project_structure()
        print("\n请确认文件已存在，或者输入文件路径:")
        custom_path = input("请输入完整的文件路径（或按Enter跳过）: ").strip()
        if custom_path and os.path.exists(custom_path):
            comments_file_path = custom_path
        else:
            print("\n❌ 未找到评论爬虫文件")
            print("请检查：")
            print("  1. 确保评论爬虫文件存在")
            print("  2. 文件名可能是: comments_crawler.py")
            print("  3. 文件可能在项目根目录或子目录中")
            input("\n按Enter键返回主菜单...")
            return

    print("\n即将运行评论爬虫，程序会提示您输入：")
    print("  1. B站Cookie（用于绕过反爬）")
    print("  2. 视频BV号（如：BV1xx411c7mz）")
    print("\n⚠️ 注意：")
    print("  - 程序会抓取最多200页评论")
    print("  - 抓取过程中会显示进度和统计信息")
    print("  - 最终数据会保存到 'B站评论数据' 目录")

    response = input("\n是否现在运行评论爬虫？(y/n): ").strip().lower()
    if response != 'y':
        print("已取消运行评论爬虫")
        input("\n按Enter键返回主菜单...")
        return

    print("\n" + "=" * 60)
    print("开始运行评论爬虫...")
    print("=" * 60)

    try:
        original_dir = os.getcwd()
        target_dir = os.path.dirname(comments_file_path) or original_dir
        os.chdir(target_dir)
        result = subprocess.run(
            [sys.executable, os.path.basename(comments_file_path)],
            capture_output=False,
            text=True
        )
        os.chdir(original_dir)
        if result.returncode == 0:
            print("\n✅ 评论爬虫运行完成！")
        else:
            print(f"\n❌ 评论爬虫运行异常，退出码: {result.returncode}")
            if result.stderr:
                print(f"错误输出: {result.stderr[:500]}")
    except FileNotFoundError:
        print(f"\n❌ 文件未找到: {comments_file_path}")
    except Exception as e:
        print(f"\n❌ 运行评论爬虫时出错: {str(e)}")

    input("\n按Enter键返回主菜单...")


def run_interaction_crawler():
    """运行互动数据爬虫"""
    clear_screen()
    show_banner()
    print("\n" + "=" * 60)
    print("📈 启动B站互动数据爬虫")
    print("=" * 60)
    print("功能说明：")
    print("  - 搜索指定关键词和时间范围内的视频")
    print("  - 采集视频的播放量、点赞、投币、收藏等互动数据")
    print("  - 支持批量处理多个关键词")
    print("  - 导出为CSV文件")
    print("-" * 60)

    interaction_file_name = "interaction_data.py"
    interaction_file_path = find_crawler_file(interaction_file_name)

    if not interaction_file_path:
        print(f"❌ 错误：找不到 {interaction_file_name}")
        print("\n根据您的目录结构，文件应该在: platforms/bilibili/interaction_data.py")
        show_current_project_structure()
        print("\n请确认文件已存在，或者输入文件路径:")
        custom_path = input("请输入完整的文件路径（或按Enter跳过）: ").strip()
        if custom_path and os.path.exists(custom_path):
            interaction_file_path = custom_path
        else:
            project_root = get_project_root()
            common_paths = [
                os.path.join(project_root, "platforms", "bilibili", "interaction_data.py"),
                os.path.join(project_root, "interaction_data.py"),
            ]
            for path in common_paths:
                if os.path.exists(path):
                    interaction_file_path = path
                    break
            if not interaction_file_path:
                print("\n❌ 未找到互动数据爬虫文件")
                print("请检查 platforms/bilibili/interaction_data.py 是否存在")
                input("\n按Enter键返回主菜单...")
                return

    print(f"✅ 找到文件: {os.path.basename(interaction_file_path)}")
    print(f"   文件位置: {os.path.dirname(interaction_file_path)}")
    print("\n当前配置：")
    print("  - 每个关键词抓取视频数: 900")
    print("  - 默认关键词: 科技, 数码, 游戏")
    print("  - 输出目录: bilibili_crawl_output")
    print("\n⚠️ 注意：")
    print("  - 需要使用Chrome浏览器和chromedriver")
    print("  - 需要登录B站账号获取Cookie")
    print("  - 采集过程较慢，请耐心等待")

    response = input("\n是否现在运行互动数据爬虫？(y/n): ").strip().lower()
    if response != 'y':
        print("已取消运行互动数据爬虫")
        input("\n按Enter键返回主菜单...")
        return

    print("\n" + "=" * 60)
    print("开始运行互动数据爬虫...")
    print("=" * 60)
    print("⚠️ 提示：")
    print("  1. 程序会打开Chrome浏览器窗口")
    print("  2. 您需要按提示登录B站账号")
    print("  3. 采集过程会自动进行")

    try:
        original_dir = os.getcwd()
        target_dir = os.path.dirname(interaction_file_path) or original_dir
        os.chdir(target_dir)
        result = subprocess.run(
            [sys.executable, os.path.basename(interaction_file_path)],
            capture_output=False,
            text=True
        )
        os.chdir(original_dir)
        if result.returncode == 0:
            print("\n✅ 互动数据爬虫运行完成！")
        else:
            print(f"\n❌ 互动数据爬虫运行异常，退出码: {result.returncode}")
            if result.stderr:
                print(f"错误输出: {result.stderr[:500]}")
    except FileNotFoundError:
        print(f"\n❌ 文件未找到: {interaction_file_path}")
    except Exception as e:
        print(f"\n❌ 运行互动数据爬虫时出错: {str(e)}")

    input("\n按Enter键返回主菜单...")


def run_danmu_crawler():
    """运行弹幕爬虫"""
    clear_screen()
    show_banner()
    print("\n" + "=" * 60)
    print("💬 启动B站弹幕爬虫")
    print("=" * 60)
    print("功能说明：")
    print("  - 异步采集B站视频弹幕数据")
    print("  - 支持批量处理多个BV号")
    print("  - 自动解析弹幕发送时间和内容")
    print("  - 导出为Excel文件")
    print("-" * 60)

    possible_names = ["danmu_crawler.py", "danmaku_crawler.py", "bilibili_danmu.py"]
    danmu_file_path = None

    for file_name in possible_names:
        file_path = find_crawler_file(file_name)
        if file_path:
            danmu_file_path = file_path
            print(f"✅ 找到文件: {os.path.basename(file_path)}")
            print(f"   文件位置: {os.path.dirname(file_path)}")
            break

    if not danmu_file_path:
        print("❌ 错误：找不到弹幕爬虫文件")
        print("\n正在搜索的文件名:", ", ".join(possible_names))
        show_current_project_structure()
        print("\n请确认文件已存在，或者输入文件路径:")
        custom_path = input("请输入完整的文件路径（或按Enter跳过）: ").strip()
        if custom_path and os.path.exists(custom_path):
            danmu_file_path = custom_path
        else:
            print("\n❌ 未找到弹幕爬虫文件")
            print("请检查：")
            print("  1. 确保弹幕爬虫文件存在")
            print("  2. 文件名可能是: danmu_crawler.py")
            print("  3. 文件可能在项目根目录或子目录中")
            input("\n按Enter键返回主菜单...")
            return

    try:
        with open(danmu_file_path, 'r', encoding='utf-8') as f:
            content = f.read()
            if 'target_bvids' in content:
                start = content.find('target_bvids = [')
                if start != -1:
                    end = content.find(']', start)
                    bvid_section = content[start:end+1]
                    print("\n当前配置的BV号列表：")
                    print("  " + bvid_section)
    except:
        print("\n(无法读取文件内容)")

    print("\n⚠️ 注意：")
    print("  - 需要在代码中编辑BV号列表")
    print("  - 异步请求，采集速度较快")
    print("  - 输出到 'bilibili_danmu_output' 目录")

    response = input("\n是否现在运行弹幕爬虫？(y/n): ").strip().lower()
    if response != 'y':
        print("已取消运行弹幕爬虫")
        input("\n按Enter键返回主菜单...")
        return

    print("\n" + "=" * 60)
    print("开始运行弹幕爬虫...")
    print("=" * 60)

    try:
        original_dir = os.getcwd()
        target_dir = os.path.dirname(danmu_file_path) or original_dir
        os.chdir(target_dir)
        result = subprocess.run(
            [sys.executable, os.path.basename(danmu_file_path)],
            capture_output=False,
            text=True
        )
        os.chdir(original_dir)
        if result.returncode == 0:
            print("\n✅ 弹幕爬虫运行完成！")
        else:
            print(f"\n❌ 弹幕爬虫运行异常，退出码: {result.returncode}")
            if result.stderr:
                print(f"错误输出: {result.stderr[:500]}")
    except FileNotFoundError:
        print(f"\n❌ 文件未找到: {danmu_file_path}")
    except Exception as e:
        print(f"\n❌ 运行弹幕爬虫时出错: {str(e)}")

    input("\n按Enter键返回主菜单...")


def run_full_pipeline():
    """运行完整的采集流程"""
    clear_screen()
    show_banner()
    print("\n" + "=" * 60)
    print("🔄 启动完整数据采集流程")
    print("=" * 60)
    print("流程说明：")
    print("  1. 📝 评论爬虫 - 抓取指定视频的评论")
    print("  2. 📈 互动数据爬虫 - 搜索相关视频的互动数据")
    print("  3. 💬 弹幕爬虫 - 采集视频弹幕")
    print("-" * 60)
    print("\n⚠️ 重要提示：")
    print("  - 这个过程可能需要较长时间（1-3小时）")
    print("  - 您需要分别配置每个爬虫的参数")
    print("  - 建议在良好的网络环境下运行")

    response = input("\n是否继续运行完整流程？(y/n): ").strip().lower()
    if response != 'y':
        print("已取消运行完整流程")
        input("\n按Enter键返回主菜单...")
        return

    print("\n" + "=" * 60)
    print("第1步：运行评论爬虫")
    print("=" * 60)
    run_comments_crawler()

    print("\n" + "=" * 60)
    print("第2步：运行互动数据爬虫")
    print("=" * 60)
    run_interaction_crawler()

    print("\n" + "=" * 60)
    print("第3步：运行弹幕爬虫")
    print("=" * 60)
    run_danmu_crawler()

    print("\n" + "=" * 60)
    print("✅ 完整数据采集流程已完成！")
    print("=" * 60)
    print("\n已采集的数据位于以下目录：")
    print("  - 评论数据: B站评论数据/")
    print("  - 互动数据: bilibili_crawl_output/")
    print("  - 弹幕数据: bilibili_danmu_output/")

    input("\n按Enter键返回主菜单...")


def show_data_files():
    """显示已采集的数据文件"""
    clear_screen()
    show_banner()
    print("\n" + "=" * 60)
    print("📁 已采集的数据文件")
    print("=" * 60)

    project_root = get_project_root()
    directories = {
        "评论数据": os.path.join(project_root, "B站评论数据"),
        "互动数据": os.path.join(project_root, "bilibili_crawl_output"),
        "弹幕数据": os.path.join(project_root, "bilibili_danmu_output"),
        "评论输出": os.path.join(project_root, "bilibili_comment_output")
    }

    for data_type, dir_path in directories.items():
        dir_name = os.path.basename(dir_path)
        print(f"\n{data_type} ({dir_name}/):")
        print("-" * 40)

        if os.path.exists(dir_path) and os.path.isdir(dir_path):
            files = os.listdir(dir_path)
            if files:
                excel_files = [f for f in files if f.endswith(('.xlsx', '.xls'))]
                csv_files = [f for f in files if f.endswith('.csv')]

                if excel_files:
                    print("  Excel文件:")
                    for i, file in enumerate(sorted(excel_files)[:5]):
                        file_path = os.path.join(dir_path, file)
                        size = os.path.getsize(file_path) if os.path.isfile(file_path) else 0
                        size_str = f"{size/1024:.1f}KB" if size < 1024*1024 else f"{size/(1024*1024):.1f}MB"
                        print(f"    {i+1:2d}. {file} ({size_str})")

                if csv_files:
                    print("  CSV文件:")
                    for i, file in enumerate(sorted(csv_files)[:5]):
                        file_path = os.path.join(dir_path, file)
                        size = os.path.getsize(file_path) if os.path.isfile(file_path) else 0
                        size_str = f"{size/1024:.1f}KB" if size < 1024*1024 else f"{size/(1024*1024):.1f}MB"
                        print(f"    {i+1:2d}. {file} ({size_str})")

                other_files = [f for f in files if not f.endswith(('.xlsx', '.xls', '.csv'))]
                if other_files and len(other_files) > 0:
                    print(f"  其他文件: {len(other_files)} 个")
            else:
                print("  (暂无文件)")
        else:
            print("  (目录不存在)")

    print("\n" + "=" * 60)
    response = input("\n是否打开数据目录？(y/n): ").strip().lower()
    if response == 'y':
        for dir_path in directories.values():
            if os.path.exists(dir_path):
                try:
                    if os.name == 'nt':
                        os.startfile(dir_path)
                    elif os.name == 'posix':
                        subprocess.run(['open' if sys.platform == 'darwin' else 'xdg-open', dir_path])
                except:
                    pass

    input("\n按Enter键返回主菜单...")


def show_settings():
    """显示配置与设置"""
    clear_screen()
    show_banner()
    print("\n" + "=" * 60)
    print("🔧 配置与设置")
    print("=" * 60)

    project_root = get_project_root()

    print("\n📁 文件配置：")
    print("-" * 40)
    files = {
        "评论爬虫": "comments_crawler.py",
        "互动数据爬虫": "interaction_data.py",
        "弹幕爬虫": "danmu_crawler.py"
    }

    for name, filename in files.items():
        file_path = find_crawler_file(filename)
        if file_path:
            size = os.path.getsize(file_path) if os.path.isfile(file_path) else 0
            mtime = datetime.fromtimestamp(os.path.getmtime(file_path)).strftime("%Y-%m-%d %H:%M:%S")
            print(f"  ✅ {name}: {os.path.basename(file_path)} ({size/1024:.1f}KB, 修改于{mtime})")
            print(f"      路径: {file_path}")
        else:
            print(f"  ❌ {name}: {filename} (文件未找到)")

    print("\n📂 输出目录：")
    print("-" * 40)
    directories = [
        os.path.join(project_root, "B站评论数据"),
        os.path.join(project_root, "bilibili_crawl_output"),
        os.path.join(project_root, "bilibili_danmu_output"),
        os.path.join(project_root, "bilibili_comment_output")
    ]

    for dir_path in directories:
        dir_name = os.path.basename(dir_path)
        if os.path.exists(dir_path):
            file_count = len([f for f in os.listdir(dir_path) if os.path.isfile(os.path.join(dir_path, f))])
            print(f"  📁 {dir_name}/ (已存在, {file_count}个文件)")
        else:
            print(f"  📁 {dir_name}/ (不存在)")

    print("\n🖥️ 系统信息：")
    print("-" * 40)
    print(f"  操作系统: {os.name} ({sys.platform})")
    print(f"  Python版本: {sys.version.split()[0]}")
    print(f"  工作目录: {os.getcwd()}")
    print(f"  项目目录: {project_root}")

    print("\n" + "=" * 60)
    print("\n配置选项：")
    print("  1. 查看评论爬虫配置")
    print("  2. 查看互动数据爬虫配置")
    print("  3. 查看弹幕爬虫配置")
    print("  4. 创建缺失的目录")
    print("  5. 显示项目结构")
    print("  0. 返回主菜单")

    choice = input("\n请选择操作: ").strip()

    if choice == "1":
        show_file_content("comments_crawler.py", 50)
    elif choice == "2":
        show_file_content("interaction_data.py", 50)
    elif choice == "3":
        show_file_content("danmu_crawler.py", 50)
    elif choice == "4":
        create_missing_dirs()
    elif choice == "5":
        show_current_project_structure()
        input("\n按Enter键继续...")

    input("\n按Enter键返回主菜单...")


def show_file_content(filename, lines=30):
    """显示文件内容的前N行"""
    clear_screen()
    print(f"\n文件内容: {filename}")
    print("=" * 60)

    file_path = find_crawler_file(filename)
    if file_path and os.path.exists(file_path):
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                for i, line in enumerate(f):
                    if i >= lines:
                        print(f"... (只显示前{lines}行，文件有更多内容)")
                        break
                    print(line.rstrip())
        except Exception as e:
            print(f"读取文件时出错: {str(e)}")
    else:
        print("文件未找到")


def create_missing_dirs():
    """创建缺失的目录"""
    project_root = get_project_root()
    directories = [
        os.path.join(project_root, "B站评论数据"),
        os.path.join(project_root, "bilibili_crawl_output"),
        os.path.join(project_root, "bilibili_danmu_output"),
        os.path.join(project_root, "bilibili_comment_output"),
        os.path.join(project_root, "config"),
        os.path.join(project_root, "utils")
    ]

    print("\n正在创建缺失的目录...")

    for dir_path in directories:
        dir_name = os.path.basename(dir_path)
        if not os.path.exists(dir_path):
            try:
                os.makedirs(dir_path, exist_ok=True)
                print(f"  ✅ 已创建目录: {dir_name}/")
            except Exception as e:
                print(f"  ❌ 创建目录失败 {dir_name}: {str(e)}")
        else:
            print(f"  📁 目录已存在: {dir_name}/")

    print("\n✅ 目录创建完成！")


# ========== 特征词情感范围分析（豆包API版） ==========
def run_feature_sentiment_analysis():
    """特征词情感范围分析 - 使用豆包API分析互动数据CSV"""
    clear_screen()
    show_banner()
    print("\n" + "=" * 60)
    print("🎯 特征词情感范围分析")
    print("=" * 60)
    print("功能说明：")
    print("  基于互动数据爬虫采集的CSV文件（位于 bilibili_crawl_output），")
    print("  选取点赞数前60的视频，计算加权得分（点赞40%+投币60%），")
    print("  生成柱状图，并使用豆包API对视频标题进行情感分析，")
    print("  输出详细报告和数据表。")
    print("-" * 60)

    if not DOUBAO_AVAILABLE:
        print("❌ 豆包情感分析模块未加载，无法使用此功能。")
        print("请确保文件存在：analysis/doubao_analysis/doubaosentiment_analysis.py")
        input("按Enter键返回主菜单...")
        return

    # 定义输入输出目录
    input_dir = r"D:\bilibili_data_tool\bilibili_crawl_output"
    output_dir = r"D:\bilibili_data_tool\bilbil_crawl_analysis_out"

    if not os.path.isdir(input_dir):
        print(f"❌ 输入目录不存在：{input_dir}")
        print("请先运行互动数据爬虫生成数据。")
        input("按Enter键返回主菜单...")
        return

    # 列出所有CSV文件
    csv_files = glob.glob(os.path.join(input_dir, "*.csv"))
    if not csv_files:
        print(f"❌ 目录 {input_dir} 中没有找到CSV文件。")
        input("按Enter键返回主菜单...")
        return

    print("\n请选择要分析的CSV文件：")
    for i, f in enumerate(csv_files, 1):
        print(f"{i}. {os.path.basename(f)}")
    print("0. 返回主菜单")

    choice = input("请输入编号: ").strip()
    if choice == "0":
        return

    try:
        idx = int(choice) - 1
        if idx < 0 or idx >= len(csv_files):
            print("❌ 无效选择")
            input("按Enter键继续...")
            return
        selected = csv_files[idx]
    except ValueError:
        print("❌ 请输入有效数字")
        input("按Enter键继续...")
        return

    print(f"\n开始分析文件：{os.path.basename(selected)}")
    print("这可能需要一些时间（调用豆包API进行60条标题分析）...")

    try:
        # 创建输出目录
        os.makedirs(output_dir, exist_ok=True)

        # 调用豆包情感分析模块
        results = doubao_sentiment(selected, output_dir)

        print("\n✅ 分析完成！生成的文件：")
        print(f"  📊 柱状图: {results['plot']}")
        print(f"  📄 报告: {results['report']}")
        print(f"  📋 详细数据: {results['details']}")

        # 可选：在Windows下自动打开报告
        if os.name == 'nt':
            open_report = input("\n是否打开报告文件？(y/n): ").strip().lower()
            if open_report == 'y':
                os.startfile(results['report'])
    except Exception as e:
        print(f"\n❌ 分析过程中出错：{e}")

    input("\n按Enter键返回主菜单...")


# ———— 新增功能：评论与弹幕联动分析 ————
def run_comment_danmu_analysis():
    """
    调用 comment_danmu_analysis.py 执行评论（豆包API）和弹幕（本地模型）情感分析，
    并生成词云图和LDA主题饼图。
    """
    clear_screen()
    show_banner()
    print("\n" + "=" * 60)
    print("💬 评论与弹幕情感分析 - 豆包API + 本地模型")
    print("=" * 60)
    print("功能说明：")
    print("  - 评论：读取 bilibili_comment_output/ 下的 Excel，使用豆包API进行情感分析")
    print("  - 弹幕：读取 bilibili_danmu_output/ 下的 Excel，使用本地模型分析")
    print("  - 输出：情感标注结果、分情感词云图、评论LDA主题饼图")
    print("  - 输出目录：bilbil_cd_analysis_out/")
    print("-" * 60)

    if not CD_ANALYSIS_AVAILABLE:
        print("❌ 评论弹幕分析模块未加载，无法使用此功能。")
        print("具体错误已在程序启动时显示（若被清屏，请重新启动程序查看）。")
        input("按Enter键返回主菜单...")
        return

    print("\n即将开始分析，此过程可能需要较长时间（尤其是调用豆包API）。")
    response = input("是否继续？(y/n): ").strip().lower()
    if response != 'y':
        print("已取消分析。")
        input("按Enter键返回主菜单...")
        return

    try:
        # 直接调用 comment_danmu_analysis 的 main 函数
        comment_danmu_analysis.main()
    except Exception as e:
        print(f"\n❌ 分析过程中出错：{e}")
    input("\n按Enter键返回主菜单...")


def main():
    """主程序入口"""
    project_root = get_project_root()
    os.chdir(project_root)

    while True:
        try:
            clear_screen()
            show_banner()
            show_main_menu()

            choice = input("请选择功能 (0-8): ").strip()

            if choice == "1":
                run_comments_crawler()
            elif choice == "2":
                run_interaction_crawler()
            elif choice == "3":
                run_danmu_crawler()
            elif choice == "4":
                run_full_pipeline()
            elif choice == "5":
                show_data_files()
            elif choice == "6":
                show_settings()
            elif choice == "7":
                run_feature_sentiment_analysis()
            elif choice == "8":
                run_comment_danmu_analysis()
            elif choice == "0":
                print("\n👋 感谢使用B站数据采集工具，再见！")
                time.sleep(1)
                break
            else:
                print("\n❌ 无效的选择，请输入0-8之间的数字")
                input("按Enter键继续...")

        except KeyboardInterrupt:
            print("\n\n⚠️ 检测到Ctrl+C，正在退出程序...")
            time.sleep(1)
            break
        except Exception as e:
            print(f"\n❌ 程序运行出错: {str(e)}")
            input("按Enter键继续...")


if __name__ == "__main__":
    # 检查必要的Python包（爬虫依赖）
    required_packages = ['requests', 'pandas', 'openpyxl', 'aiohttp']

    print("正在检查依赖包...")
    missing_packages = []

    for package in required_packages:
        try:
            __import__(package)
            print(f"  ✅ {package}")
        except ImportError:
            missing_packages.append(package)
            print(f"  ❌ {package}")

    if missing_packages:
        print(f"\n缺少以下包: {', '.join(missing_packages)}")
        response = input("是否尝试自动安装？(y/n): ").strip().lower()
        if response == 'y':
            import subprocess
            for package in missing_packages:
                print(f"正在安装 {package}...")
                subprocess.check_call([sys.executable, "-m", "pip", "install", package])
            print("✅ 依赖包安装完成！")
        else:
            print("请手动安装缺少的包后再运行程序")

    # 检查情感分析库（原功能 + 新增评论弹幕分析依赖）
    extra_packages = {
        'requests': 'requests',
        'pandas': 'pandas',
        'matplotlib': 'matplotlib',
        'jieba': 'jieba',
        'emoji': 'emoji',
        'tqdm': 'tqdm',
        'gensim': 'gensim',
        'wordcloud': 'wordcloud',
        'sklearn': 'scikit-learn'
    }
    missing_extra = []
    for mod, pkg in extra_packages.items():
        try:
            __import__(mod)
        except ImportError:
            missing_extra.append(pkg)
    if missing_extra:
        print(f"\n⚠️ 情感分析所需库未完全安装：{', '.join(missing_extra)}")
        print("如需使用分析功能，请安装：")
        print(f"   pip install {' '.join(missing_extra)}")

    main()