"""快速测试"""
import sys
sys.path.insert(0, '/mnt/models/CODE/data-download')
from download_wikihow import extract_article, get_urls_from_sitemap

test_urls = get_urls_from_sitemap()[:5]

for url in test_urls:
    print(f"\n{'='*60}")
    article = extract_article(url)
    if article:
        print(f"标题: {article['title_clean']}")
        print(f"方法数: {len(article['methods'])}")
        for m, method in enumerate(article['methods'], 1):
            print(f"  方法{m}: {method['title']}")
            print(f"    步骤数: {len(method['steps'])}")
            for s, step in enumerate(method['steps'][:2], 1):
                print(f"    步{s}: {step[:120]}...")
            if len(method['steps']) > 2:
                print(f"    ...还有 {len(method['steps'])-2} 步")
        if article.get('tips'):
            print(f"  小提示: {article['tips'][:150]}...")
    else:
        print("跳过/失败")
