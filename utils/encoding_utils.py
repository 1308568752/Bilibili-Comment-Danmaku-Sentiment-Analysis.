# bilibili_data_tool/utils/encoding_utils.py
import chardet

def fix_gb_encoding(file_path, output_path=None):
    """
    修复GB/GBK编码文件乱码，转换为UTF-8编码
    :param file_path: 原乱码文件路径
    :param output_path: 输出文件路径（默认在原文件名后加.fixed）
    :return: 修复后的文件路径
    """
    if output_path is None:
        output_path = file_path.replace(".txt", ".fixed.txt")
    
    # 自动检测文件编码
    with open(file_path, 'rb') as f:
        raw_data = f.read()
        detect_result = chardet.detect(raw_data)
        file_encoding = detect_result['encoding'] or 'gbk'  # 默认GBK
    
    # 读取并转换编码
    try:
        with open(file_path, 'r', encoding=file_encoding, errors='ignore') as f:
            content = f.read()
        
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        print(f"✅ 编码修复完成：{file_path} → {output_path}")
        return output_path
    except Exception as e:
        print(f"❌ 编码修复失败：{e}")
        return file_path