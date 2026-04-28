# 🎬 B站数据采集与分析工具 (Bilibili Data Toolkit)

一个面向 B 站创作者和数据分析爱好者的 **全自动数据收集与情感分析系统**，支持爬取视频评论、弹幕、互动数据，并通过 **豆包大模型 + 本地 NLP + SnowNLP 三重校正** 生成精准的 **分情感词云**、**主题分析** 及 **创作者友好型报告**。

[![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python)](https://www.python.org/)
[![License](https://img.shields.io/badge/license-MIT-green)](#)

> ⚡ **极速分析**：豆包 API 批处理模式，数十秒处理数百条评论，Token 消耗降低 70%  
> 🎯 **B 站特化**：内置 500+ 专属情感词典（含“更新慢”“蚌埠住了”“双厨狂喜”等）  
> 🧠 **智能校正**：强规则 + SnowNLP 二次校验。

---

## ✨ 核心功能

| 模块 | 功能 | 数据来源 |
|------|------|----------|
| **📝 评论爬虫** | 抓取指定视频的全部评论及子评论（支持 Cookie） | B 站视频 BV 号 |
| **💬 弹幕爬虫** | 分段 protobuf 接口获取完整历史弹幕 | B 站视频 BV 号 |
| **📈 互动数据爬虫** | 按关键词搜索视频，采集播放量、点赞、投币、收藏等 | B 站搜索页 |
| **⚡ 豆包极速情感分析** | 批量并发调用豆包 API，只输出情感标签，速度提升 15 倍 | 评论/弹幕/标题文本 |
| **☁️ 分情感词云** | 基于专属情感词典，生成积极/消极/中性词云（支持点赞加权） | 情感标注结果 |
| **🧠 LDA 主题挖掘** | 对各情感评论进行主题建模，输出饼图（可选） | 情感标注结果 |
| **📊 创作者报告** | 自动生成包含情感分布、高频词、标题案例、流量建议的 Markdown 表格 | 互动数据 CSV |

---

## 🚀 快速开始

### 1. 环境准备
```bash
git clone https://github.com/yourname/bilibili-toolkit.git
cd bilibili-toolkit
pip install -r requirements.txt
主要依赖：requests, pandas, matplotlib, jieba, emoji, tqdm, wordcloud, scikit-learn, gensim, snownlp, openpyxl
