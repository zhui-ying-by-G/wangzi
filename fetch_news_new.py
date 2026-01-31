#!/usr/bin/env python3
"""
全球多领域新闻聚合推送脚本
- 科技 + 经济 + 政治 + 军事
- 中外信息源均衡分布
- 按领域分类展示
"""

import os
import requests
import feedparser
from datetime import datetime, timedelta
from collections import defaultdict

# 从环境变量获取 Server 酱密钥
SENDKEY = os.getenv("SERVERCHAN_SENDKEY")
if not SENDKEY:
    raise ValueError("❌ Missing SERVERCHAN_SENDKEY environment variable!")

# 权威信息源（中外各半，涵盖四大领域）
RSS_SOURCES = [
    # === 国内源（50%）===
    ("https://sspai.com/feed", "少数派", "科技"),
    ("https://www.huxiu.com/rss.xml", "虎嗅网", "科技"), 
    ("https://www.yicai.com/api/feeds/rss/news", "第一财经", "经济"),
    ("http://www.xinhuanet.com/world/rss_world.xml", "新华网-国际", "政治"),
    ("https://mil.huanqiu.com/rss/mil_rss.xml", "环球网-军事", "军事"),
    
    # === 国外源（50%）===
    ("https://techcrunch.com/feed/", "TechCrunch", "科技"),
    ("https://www.technologyreview.com/feed/", "MIT Tech Review", "科技"),
    ("https://www.ft.com/?format=rss", "Financial Times", "经济"),
    ("https://feeds.reuters.com/reuters/worldNews", "Reuters", "政治"),
    ("http://feeds.bbci.co.uk/news/world/rss.xml", "BBC World", "政治")
]

def fetch_recent_articles():
    """
    从所有源获取过去24小时的文章
    返回: [(title, link, source, category), ...]
    """
    print("🚀 开始获取全球新闻...")
    
    all_articles = []
    successful_sources = 0
    failed_sources = 0
    
    for feed_url, source_name, category in RSS_SOURCES:
        try:
            print(f"📡 正在抓取 {source_name} ({category})...")
            feed = feedparser.parse(feed_url, agent='Mozilla/5.0')  # 设置 User-Agent 避免被屏蔽
            
            count = 0
            for entry in feed.entries[:8]:  # 每个源最多取8条
                try:
                    # 尝试多种时间格式
                    pub_time_str = entry.get('published') or entry.get('updated')
                    if pub_time_str:
                        try:
                            pub_time = datetime.strptime(pub_time_str, "%a, %d %b %Y %H:%M:%S %z")
                        except:
                            try:
                                pub_time = datetime.strptime(pub_time_str, "%a, %d %b %Y %H:%M:%S %Z")
                            except:
                                try:
                                    pub_time = datetime.strptime(pub_time_str, "%Y-%m-%dT%H:%M:%SZ")
                                except:
                                    continue  # 时间格式无法解析，跳过
                        
                        # 检查是否在过去24小时内
                        if pub_time > datetime.now(pub_time.tzinfo) - timedelta(hours=24):
                            title = entry.get('title', '无标题').strip()
                            link = entry.get('link', '').strip()
                            
                            if title and link:  # 确保标题和链接都不为空
                                all_articles.append((title, link, source_name, category))
                                count += 1
                except Exception as e:
                    continue  # 单条解析错误不影响其他条目
            
            print(f"  ✅ {source_name} 获取到 {count} 条新闻")
            successful_sources += 1
            
        except Exception as e:
            print(f"  ❌ {source_name} 抓取失败: {str(e)[:50]}...")
            failed_sources += 1
    
    print(f"📊 总体统计: {successful_sources}个源成功, {failed_sources}个源失败")
    print(f"🎯 共获取到 {len(all_articles)} 条新闻")
    
    return all_articles

def deduplicate_articles(articles):
    """
    根据标题和链接去重，保留最早抓取的版本
    """
    seen_combinations = set()
    unique_articles = []
    
    for title, link, source, category in articles:
        # 使用标题+链接作为唯一标识
        identifier = (title.strip(), link.strip())
        if identifier not in seen_combinations:
            seen_combinations.add(identifier)
            unique_articles.append((title, link, source, category))
    
    print(f"🎯 去重后剩余 {len(unique_articles)} 条新闻")
    return unique_articles

def format_message_by_category(articles):
    """
    按领域分组格式化消息
    """
    if not articles:
        return "# 📭 今日暂无重要新闻\n\n没有抓取到符合条件的新闻内容。"
    
    # 按领域分组
    grouped = defaultdict(list)
    for title, link, source, category in articles:
        grouped[category].append((title, link, source))
    
    # 按领域顺序排列
    categories_order = ["科技", "经济", "政治", "军事"]
    
    # 构建消息内容
    content_lines = [
        f"# 🌐 今日全球要闻",
        f"> 更新时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"> 数据源：{len(RSS_SOURCES)}个权威媒体",
        "",
        "---",
        ""
    ]
    
    # 按顺序处理每个类别
    for category in categories_order:
        if grouped[category]:
            content_lines.append(f"## 📡 {category}")
            
            # 按来源分组，显示来源标识
            articles_in_category = grouped[category]
            for i, (title, link, source) in enumerate(articles_in_category[:8], 1):  # 每类最多8条
                # 限制标题长度，避免过长
                display_title = title[:100] + "..." if len(title) > 100 else title
                content_lines.append(f"{i}. [{display_title}]({link})")
                content_lines.append(f"   > 来源：**{source}**")
                content_lines.append("")  # 空行分隔
            
            content_lines.append("---")  # 类别间分隔线
            content_lines.append("")
    
    # 添加统计信息
    total_count = sum(len(grouped[cat]) for cat in categories_order if grouped[cat])
    sources_used = set()
    for cat in categories_order:
        for _, _, source in grouped[cat]:
            sources_used.add(source)
    
    content_lines.extend([
        f"📊 **今日概览**",
        f"- 共推送 **{total_count}** 条新闻",
        f"- 涵盖 **{len([c for c in categories_order if grouped[c]])}** 个领域",
        f"- 数据来自 **{len(sources_used)}** 个权威媒体"
    ])
    
    return "\n".join(content_lines)

def send_to_serverchan(title, content):
    """
    发送消息到 Server 酱
    """
    try:
        api_url = f"https://sctapi.ftqq.com/{SENDKEY}.send"
        payload = {
            'title': title,
            'desp': content
        }
        
        response = requests.post(api_url, data=payload, timeout=15)
        
        if response.status_code == 200:
            result = response.json()
            if result.get('data', {}).get('error') == 'SUCCESS':
                print("✅ 推送成功！")
                return True
            else:
                print(f"❌ 推送失败: {result}")
                return False
        else:
            print(f"❌ HTTP错误: {response.status_code}")
            return False
            
    except Exception as e:
        print(f"❌ 发送异常: {str(e)}")
        return False

def main():
    """
    主函数
    """
    print("="*50)
    print("🚀 全球多领域新闻聚合系统启动")
    print(f"📅 当前时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("="*50)
    
    try:
        # 1. 获取新闻
        raw_articles = fetch_recent_articles()
        
        # 2. 去重
        unique_articles = deduplicate_articles(raw_articles)
        
        # 3. 按领域分组格式化
        formatted_message = format_message_by_category(unique_articles)
        
        # 4. 发送推送
        success = send_to_serverchan("🌐 今日全球要闻", formatted_message)
        
        if success:
            print("🎉 任务完成！新闻已成功推送")
        else:
            print("⚠️ 推送失败，请检查 Server 酱密钥或网络连接")
            exit(1)  # 非0退出码，表示失败
            
    except Exception as e:
        print(f"❌ 程序执行出错: {str(e)}")
        import traceback
        traceback.print_exc()
        exit(1)

if __name__ == "__main__":
    main()
