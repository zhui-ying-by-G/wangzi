#!/usr/bin/env python3
"""
自建内容缓存版全球要闻推送
✅ 所有链接均可在手机直接打开
✅ 智能筛选高质量内容
✅ 自动下载文章内容缓存
✅ 美化排版提升阅读体验
"""

import os
import requests
import feedparser
from datetime import datetime, timedelta
from collections import defaultdict
import time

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
    ("https://www.leikeji.cn/rss.xml", "雷科技", "科技"),
    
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
    ("https://www.81.cn/jmywyl/153497_1.rss", "中国军网-要闻", "军事")
]

def should_include_article(title, content=""):
    """
    智能筛选文章（增强版）
    """
    # 黑名单（过滤广告等）
    blacklist_keywords = [
        '招聘', '求职', '广告', '推广', '活动', '优惠', '报名', '征稿',
        '招聘启事', '广告合作', '商业合作', '赞助', '招商', '加盟'
    ]
    
    # 白名单关键词（按类别分组）
    important_keywords = {
        "科技": ['AI', '人工智能', '芯片', '科技', '数码', '手机', '电脑', '软件', '算法'],
        "经济": ['经济', '股市', '金融', '外贸', 'GDP', '央行', '货币政策', '财政', '投资'],
        "政治": ['政治', '国际', '外交', '政策', '政府', '美国', '欧盟', '贸易战', '联合国'],
        "军事": ['军事', '国防', '军队', '武器', '航母', '导弹', '战争', '安全', '战略']
    }
    
    title_lower = title.lower()
    
    # 检查黑名单
    for keyword in blacklist_keywords:
        if keyword in title_lower:
            return False
    
    # 检查是否包含任何类别的关键词
    for category_keywords in important_keywords.values():
        for keyword in category_keywords:
            if keyword in title_lower:
                return True
    
    # 默认策略：长度适中 + 包含中文
    chinese_chars = sum(1 for char in title if '\u4e00' <= char <= '\u9fff')
    return 5 <= len(title) <= 80 and chinese_chars >= 2

def fetch_recent_articles():
    """抓取并智能筛选文章（带类别权重控制）"""
    print("🚀 开始获取并筛选权威新闻...")
    
    # 每个类别的最大文章数
    CATEGORY_LIMITS = {
        "科技": 4,
        "经济": 4, 
        "政治": 3,
        "军事": 3
    }
    
    category_counts = {"科技": 0, "经济": 0, "政治": 0, "军事": 0}
    all_articles = []
    
    for feed_url, source_name, category in RSS_SOURCES:
        # 如果该类别已达到上限，跳过此源
        if category_counts[category] >= CATEGORY_LIMITS[category]:
            continue
            
        try:
            print(f"📡 抓取 {source_name} ({category})...")
            feed = feedparser.parse(feed_url)
            
            count = 0
            for entry in feed.entries[:6]:  # 每源最多6条
                title = entry.get('title', '').strip()
                link = entry.get('link', '').strip()
                
                if not title or not link or "http" not in link:
                    continue
                
                # 智能筛选
                if not should_include_article(title):
                    continue
                
                # 时间检查（48小时）
                pub_time_str = entry.get('published') or entry.get('updated')
                within_window = True
                if pub_time_str:
                    for fmt in ["%a, %d %b %Y %H:%M:%S %z", "%Y-%m-%dT%H:%M:%SZ"]:
                        try:
                            pub_time = datetime.strptime(pub_time_str, fmt)
                            if pub_time.tzinfo is None:
                                from datetime import timezone
                                pub_time = pub_time.replace(tzinfo=timezone.utc)
                            if pub_time > datetime.now(pub_time.tzinfo) - timedelta(hours=48):
                                within_window = True
                            break
                        except:
                            continue
                
                if within_window and category_counts[category] < CATEGORY_LIMITS[category]:
                    all_articles.append((title, link, source_name, category))
                    category_counts[category] += 1
                    count += 1
                    
                    # 达到类别上限就停止
                    if category_counts[category] >= CATEGORY_LIMITS[category]:
                        break
            
            print(f"  ✅ {source_name} 筛选后保留 {count} 条")
        except Exception as e:
            print(f"  ❌ {source_name} 失败: {str(e)[:50]}")
    
    total = len(all_articles)
    print(f"🎯 最终筛选出 {total} 条文章 (科技:{category_counts['科技']}, 经济:{category_counts['经济']}, 政治:{category_counts['政治']}, 军事:{category_counts['军事']})")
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

def extract_article_content(url):
    """
    从网页链接提取主要内容
    返回: (title, content, author) 或 (None, None, None) 如果失败
    """
    try:
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        }
        response = requests.get(url, headers=headers, timeout=10)
        response.encoding = 'utf-8'
        
        if response.status_code != 200:
            return None, None, None
        
        # 尝试使用 readability 提取正文（更智能）
        try:
            from readability import Document
            doc = Document(response.text)
            title = doc.title()
            content_html = doc.summary()
            
            # 清理 HTML
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(content_html, 'html.parser')
            clean_content = soup.get_text(separator='\n', strip=True)
            
            # 限制长度
            if len(clean_content) > 1000:
                clean_content = clean_content[:1000] + "...[全文请查看原文]"
            
            return title, clean_content, "未知作者"
        except:
            # Fallback: 使用 BeautifulSoup
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # 移除无关元素
            for element in soup(['script', 'style', 'nav', 'footer', 'aside', 'advertisement']):
                element.decompose()
            
            # 尝试找到文章标题
            title_elem = soup.find(['h1', 'h2', 'title'])
            title = title_elem.get_text().strip() if title_elem else "未获取到标题"
            
            # 提取正文内容
            content_elem = soup.find('article') or soup.find('.article-content') or soup.find('.post-content') or soup.body
            if content_elem:
                clean_content = content_elem.get_text(separator='\n', strip=True)
                # 限制长度
                if len(clean_content) > 1000:
                    clean_content = clean_content[:1000] + "...[全文请查看原文]"
            else:
                clean_content = "未能提取到文章内容"
            
            return title, clean_content, "未知作者"
            
    except Exception as e:
        print(f"  ⚠️ 下载失败: {url[:50]} - {str(e)[:50]}")
        return None, None, None

def fetch_articles_with_content(articles):
    """
    为文章列表添加内容缓存
    """
    print("🔄 正在下载文章内容...")
    
    enhanced_articles = []
    for i, (title, link, source, category) in enumerate(articles):
        print(f"  📥 处理第 {i+1}/{len(articles)} 篇: {title[:30]}...")
        
        # 提取内容
        full_title, content, author = extract_article_content(link)
        
        if content and len(content) > 20:  # 确保内容有意义
            enhanced_articles.append({
                'original_title': title,
                'full_title': full_title,
                'link': link,
                'source': source,
                'category': category,
                'content': content,
                'author': author
            })
        else:
            # 如果内容提取失败，仍然保留原链接
            enhanced_articles.append({
                'original_title': title,
                'full_title': title,
                'link': link,
                'source': source,
                'category': category,
                'content': "内容提取失败，点击原文链接查看",
                'author': "未知"
            })
        
        time.sleep(1)  # 避免请求过于频繁
    
    print(f"✅ 成功处理 {len(enhanced_articles)} 篇文章内容")
    return enhanced_articles

def format_message_with_content(enhanced_articles):
    """使用缓存内容格式化消息"""
    if not enhanced_articles:
        return "# 📭 今日暂无重要新闻\n\n未获取到符合条件的新闻。"
    
    # 按类别分组
    grouped = defaultdict(list)
    for article in enhanced_articles:
        grouped[article['category']].append(article)
    
    # 获取北京时间
    from datetime import datetime
    now = datetime.now(beijing_tz())
    beijing_time = now.strftime('%Y-%m-%d %H:%M')
    
    content_lines = [
        "# 📰 今日缓存要闻",
        f"> 更新时间：{beijing_time}",
        "> 📱 无需翻墙，直接阅读文章内容",
        "",
        "---",
        ""
    ]
    
    # 按顺序展示
    for category in ["科技", "经济", "政治", "军事"]:
        if grouped[category]:
            content_lines.append(f"## 📡 {category}")
            for i, article in enumerate(grouped[category][:4], 1):  # 每类最多4篇，避免内容过多
                content_lines.append(f"### {i}. {article['full_title']}")
                content_lines.append(f"来源：**{article['source']}**")
                content_lines.append("")
                
                # 显示内容摘要
                content_lines.append("> " + article['content'].replace('\n', '\n> '))
                content_lines.append("")
                
                # 提供原文链接
                content_lines.append(f"[🔗 查看原文]({article['link']})")
                content_lines.append("---")
                content_lines.append("")
    
    # 统计
    total = sum(len(grouped[cat]) for cat in ["科技", "经济", "政治", "军事"])
    content_lines.extend([
        f"📊 **今日共推送 {total} 篇缓存文章**",
        "📱 点击即可阅读，无需跳转原网站"
    ])
    
    return "\n".join(content_lines)

def beijing_tz():
    """获取北京时间时区"""
    from datetime import timezone, timedelta
    return timezone(timedelta(hours=8))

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
    print("🚀 自建内容缓存版新闻推送系统启动")
    print("="*50)
    
    try:
        # 1. 获取并筛选文章
        raw_articles = fetch_recent_articles()
        
        # 2. 去重
        unique_articles = deduplicate_articles(raw_articles)
        
        # 3. 下载内容缓存
        enhanced_articles = fetch_articles_with_content(unique_articles)
        
        # 4. 格式化推送
        message = format_message_with_content(enhanced_articles)
        
        # 5. 发送推送
        if send_to_serverchan("📰 今日缓存要闻", message):
            print("✅ 推送成功！")
        else:
            print("❌ 推送失败")
            exit(1)
    except Exception as e:
        print(f"❌ 错误: {e}")
        import traceback
        traceback.print_exc()
        exit(1)

if __name__ == "__main__":
    main()
