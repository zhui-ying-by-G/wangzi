#!/usr/bin/env python3
"""
每日科技新闻推送脚本
Author: TechNews Bot
"""

import os
import requests
import feedparser
from datetime import datetime, timedelta

# 从环境变量获取 Server 酱密钥
SENDKEY = os.getenv("SERVERCHAN_SENDKEY")
if not SENDKEY:
    raise ValueError("❌ Missing SERVERCHAN_SENDKEY environment variable!")

# 中文科技 RSS 源列表
RSS_FEEDS = [
    ("https://sspai.com/feed", "少数派"),
    ("https://www.huxiu.com/rss.xml", "虎嗅网"),
    ("https://36kr.com/feed", "36氪"),
]

def fetch_recent_articles(feed_url, source_name):
    """
    从指定 RSS 源获取过去24小时的文章
    """
    try:
        print(f"🔍 Fetching from {source_name}...")
        feed = feedparser.parse(feed_url)
        
        recent_articles = []
        for entry in feed.entries[:10]:  # 获取最近10条
            title = entry.get('title', '无标题')
            link = entry.get('link', '')
            published = entry.get('published', None)
            
            if published:
                # 解析发布时间
                try:
                    pub_time = datetime.strptime(published, "%a, %d %b %Y %H:%M:%S %z")
                except:
                    # 尝试另一种格式
                    try:
                        pub_time = datetime.strptime(published, "%a, %d %b %Y %H:%M:%S %Z")
                    except:
                        continue  # 跳过无法解析的时间
                
                # 检查是否在过去24小时内
                if pub_time > datetime.now(pub_time.tzinfo) - timedelta(hours=24):
                    recent_articles.append({
                        'title': title,
                        'link': link,
                        'date': pub_time.strftime("%Y-%m-%d %H:%M"),
                        'source': source_name
                    })
                    print(f"  ✓ Found: {title[:50]}...")
        
        print(f"  ✅ Got {len(recent_articles)} recent articles from {source_name}")
        return recent_articles
        
    except Exception as e:
        print(f"❌ Error fetching {source_name}: {str(e)}")
        return []

def deduplicate_articles(articles):
    """
    根据链接去重，保留最新的一条
    """
    seen_links = set()
    unique_articles = []
    
    for article in articles:
        link = article['link']
        if link not in seen_links:
            seen_links.add(link)
            unique_articles.append(article)
    
    return unique_articles

def format_message(articles):
    """
    格式化推送消息
    """
    if not articles:
        return "📭 今天没有新的科技资讯。"
    
    # 按时间排序（最新的在前）
    sorted_articles = sorted(articles, key=lambda x: x['date'], reverse=True)
    
    title = "📰 今日科技热点"
    content_lines = [f"# {title}", ""]
    
    for i, article in enumerate(sorted_articles[:15], 1):  # 最多显示15条
        content_lines.append(f"**{i}. [{article['title']}]({article['link']})**")
        content_lines.append(f"> 📅 时间: {article['date']}")
        content_lines.append(f"> 🏷️ 来源: {article['source']}")
        content_lines.append("")  # 空行分隔
    
    content_lines.append("---")
    content_lines.append(f"📊 共 {len(sorted_articles)} 条新闻 | 更新于 {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    
    return "\n".join(content_lines)

def send_to_serverchan(title, content):
    """
    发送消息到 Server 酱
    """
    if not SENDKEY:
        print("⚠️ No Server 酱密钥，跳过发送")
        return False
    
    try:
        api_url = f"https://sctapi.ftqq.com/{SENDKEY}.send"
        payload = {
            'title': title,
            'desp': content
        }
        
        response = requests.post(api_url, data=payload, timeout=10)
        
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
    print("🚀 开始获取科技新闻...")
    
    # 获取所有源的文章
    all_articles = []
    for feed_url, source_name in RSS_FEEDS:
        articles = fetch_recent_articles(feed_url, source_name)
        all_articles.extend(articles)
    
    # 去重
    unique_articles = deduplicate_articles(all_articles)
    print(f"🎯 去重后共 {len(unique_articles)} 条新闻")
    
    # 格式化消息
    message_content = format_message(unique_articles)
    
    # 发送推送
    success = send_to_serverchan("📰 今日科技热点", message_content)
    
    if success:
        print("🎉 任务完成！")
    else:
        print("⚠️ 推送失败，请检查 Server 酱密钥")
        exit(1)  # 退出码非0，表示失败

if __name__ == "__main__":
    main()
