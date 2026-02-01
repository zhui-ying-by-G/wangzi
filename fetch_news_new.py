#!/usr/bin/env python3
"""
国内可访问版全球要闻推送
✅ 所有链接均可在手机直接打开
✅ 覆盖科技/经济/政治/军事四大领域
✅ 全中文权威信源
"""

import os
import requests
import feedparser
from datetime import datetime, timedelta
from collections import defaultdict

# 获取 Server 酱密钥
SENDKEY = os.getenv("SERVERCHAN_SENDKEY")
if not SENDKEY:
    raise ValueError("❌ Missing SERVERCHAN_SENDKEY environment variable!")

# 全部为国内可访问的中文权威信息源（100% 无需翻墙）
RSS_SOURCES = [
    # === 科技 ===
    ("https://sspai.com/feed", "少数派", "科技"),
    ("https://www.huxiu.com/rss.xml", "虎嗅网", "科技"),
    ("https://36kr.com/feed", "36氪", "科技"),
    ("https://www.leikeji.cn/rss.xml", "雷科技", "科技"),  # 新增
    
    # === 经济 ===
    ("https://www.yicai.com/api/feeds/rss/news", "第一财经", "经济"),
    ("https://finance.sina.com.cn/rss/rollnews.xml", "新浪财经", "经济"),
    ("https://rss.caixin.com/rss/economy.xml", "财新网-经济", "经济"),
    
    # === 政治/国际 ===
    ("http://www.xinhuanet.com/world/rss_world.xml", "新华网-国际", "政治"),
    ("https://www.zaobao.com/realtime/china/rss.xml", "联合早报-中国", "政治"),
    ("https://www.thepaper.cn/rss_china.xml", "澎湃新闻-时政", "政治"),
    
    # === 军事 ===
    ("https://mil.huanqiu.com/rss/mil_rss.xml", "环球网-军事", "军事"),
    ("https://www.81.cn/jmywyl/153497_1.rss", "中国军网-要闻", "军事")  # 官方权威
]

def fetch_recent_articles():
    """抓取最近48小时内的文章（兼容无时间条目）"""
    print("🚀 开始获取国内权威新闻...")
    
    all_articles = []
    now = datetime.now()
    
    for feed_url, source_name, category in RSS_SOURCES:
        try:
            print(f"📡 抓取 {source_name} ({category})...")
            feed = feedparser.parse(feed_url)
            
            count = 0
            entries = feed.entries[:8]  # 每个源最多取8条
            
            for entry in entries:
                title = entry.get('title', '').strip()
                link = entry.get('link', '').strip()
                
                if not title or not link or "http" not in link:
                    continue
                
                # 尝试解析发布时间
                pub_time_str = entry.get('published') or entry.get('updated')
                within_window = False
                
                if pub_time_str:
                    # 尝试多种时间格式
                    for fmt in [
                        "%a, %d %b %Y %H:%M:%S %z",
                        "%a, %d %b %Y %H:%M:%S %Z",
                        "%Y-%m-%dT%H:%M:%SZ",
                        "%Y-%m-%d %H:%M:%S"
                    ]:
                        try:
                            pub_time = datetime.strptime(pub_time_str, fmt)
                            # 如果没有时区信息，当作本地时间
                            if pub_time.tzinfo is None:
                                from datetime import timezone
                                pub_time = pub_time.replace(tzinfo=timezone.utc)
                            
                            # 检查是否在48小时内
                            if pub_time > datetime.now(pub_time.tzinfo) - timedelta(hours=48):
                                within_window = True
                            break
                        except:
                            continue
                
                # 如果无法解析时间，或时间在48小时内，则收录
                if not pub_time_str or within_window:
                    all_articles.append((title, link, source_name, category))
                    count += 1
            
            print(f"  ✅ {source_name} 获取到 {count} 条")
        except Exception as e:
            print(f"  ❌ {source_name} 失败: {str(e)[:50]}")
    
    return all_articles

def deduplicate_articles(articles):
    """根据链接去重"""
    seen = set()
    unique = []
    for item in articles:
        link = item[1]
        if link not in seen:
            seen.add(link)
            unique.append(item)
    return unique

def format_message_by_category(articles):
    """按领域分组格式化消息（显示北京时间）"""
    if not articles:
        return "# 📭 今日暂无重要新闻\n\n未获取到符合条件的新闻。"
    
    # 获取北京时间
    from datetime import timezone, timedelta
    beijing_tz = timezone(timedelta(hours=8))
    beijing_time = datetime.now(beijing_tz).strftime('%Y-%m-%d %H:%M')
    
    # 构建内容
    content_lines = [
        "# 📰 今日国内权威要闻",
        f"> 更新时间：{beijing_time}",  # 显示北京时间
        "> 🌅 早晨 7:00 推送，开启全新一天",
        "> 所有链接均可在手机直接打开",
        "",
        "---",
        ""
    ]
    
    # 分组
    grouped = defaultdict(list)
    for title, link, source, category in articles:
        grouped[category].append((title, link, source))
    
    # 按顺序展示
    for category in ["科技", "经济", "政治", "军事"]:
        if grouped[category]:
            content_lines.append(f"## 📡 {category}")
            for i, (title, link, source) in enumerate(grouped[category][:6], 1):
                display_title = title[:90] + "..." if len(title) > 90 else title
                content_lines.append(f"{i}. [{display_title}]({link})")
                content_lines.append(f"   > 来源：{source}")
                content_lines.append("")
            content_lines.append("---")
            content_lines.append("")
    
    # 统计
    total = sum(len(grouped[cat]) for cat in ["科技", "经济", "政治", "军事"])
    content_lines.extend([
        f"📊 **今日共推送 {total} 条新闻**",
        "✅ 全部来自国内权威媒体，手机点开即读"
    ])
    
    return "\n".join(content_lines)
    
def send_to_serverchan(title, content):
    """发送推送"""
    try:
        response = requests.post(
            f"https://sctapi.ftqq.com/{SENDKEY}.send",
            data={"title": title, "desp": content},
            timeout=10
        )
        return response.status_code == 200
    except:
        return False

def main():
    print("="*50)
    print("📱 国内可访问版新闻推送系统启动")
    print("="*50)
    
    try:
        articles = fetch_recent_articles()
        unique_articles = deduplicate_articles(articles)
        message = format_message_by_category(unique_articles)
        
        if send_to_serverchan("📰 今日国内权威要闻", message):
            print("✅ 推送成功！")
        else:
            print("❌ 推送失败")
            exit(1)
    except Exception as e:
        print(f"❌ 错误: {e}")
        exit(1)

if __name__ == "__main__":
    main()
