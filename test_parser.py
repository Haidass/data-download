"""快速测试 wikihow 下载脚本"""
import sys
sys.path.insert(0, '/mnt/models/CODE/data-download')
from download_wikihow import extract_article, get_urls_from_sitemap, HEADERS, SITEMAP_URL
import requests
from xml.etree import ElementTree as ET

# 测试 3 篇
test_urls = get_urls_from_sitemap()[:3]

for url in test_urls:
    print(f"\n{'='*60}")
    article = extract_article(url)
    if article:
        print(f"标题: {article['title_clean']}")
        print(f"Intro: {article['intro'][:150] if article['intro'] else 'N/A'}")
        print(f"方法数: {len(article['methods'])}")
        for m, method in enumerate(article['methods'], 1):
            print(f"  方法{m}: {method['title']} ({len(method['steps'])} 步)")
            for s, step in enumerate(method['steps'][:2], 1):
                print(f"    步{s}: {step[:100]}...")
        if article.get('tips'):
            print(f"小提示: {article['tips'][:150]}...")
    else:
        print("提取失败")
