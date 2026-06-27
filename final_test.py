"""最终测试 - 测试5篇"""
import sys, json
sys.path.insert(0, '/mnt/models/CODE/data-download')
from download_wikihow import extract_article, get_urls_from_sitemap

test_urls = get_urls_from_sitemap()[:5]

for i, url in enumerate(test_urls):
    print(f"\n--- Article {i+1} ---")
    art = extract_article(url)
    if art:
        print(json.dumps(art, ensure_ascii=False, indent=2)[:500])
        print("...")
    else:
        print("SKIPPED")
