"""直接测试 download_wikihow_v2.py 的 extract_article 函数"""
import sys
sys.path.insert(0, '/mnt/models/CODE/data-download')

# 直接从模块导入（重新加载确保最新）
import importlib
import download_wikihow_v2
importlib.reload(download_wikihow_v2)
from download_wikihow_v2 import extract_article

# 测试之前0-method的5篇
test_urls = [
    'https://zh.wikihow.com/%E5%81%9C%E7%94%A8Facebook%E8%B4%A6%E6%88%B7',
    'https://zh.wikihow.com/%E5%85%8B%E6%9C%8D%E5%AF%B9%E8%89%B2%E6%83%85%E7%89%87%E7%9A%84%E6%B2%89%E8%BF%B7%EF%BC%88%E9%9D%92%E5%B0%91%E5%B9%B4%EF%BC%89',
    'https://zh.wikihow.com/%E5%85%A5%E4%BE%B5%E7%BD%91%E7%AB%99',
    'https://zh.wikihow.com/%E5%88%A0%E9%99%A4Mac%E7%94%B5%E8%84%91%E4%B8%AD%E7%9A%84Cookies',
    'https://zh.wikihow.com/%E5%83%8F%E8%BE%BE%E8%8A%AC%E5%A5%87%E4%B8%80%E6%A0%B7%E6%80%9D%E8%80%83',
]

from concurrent.futures import ThreadPoolExecutor, as_completed

results = {}
with ThreadPoolExecutor(max_workers=5) as ex:
    futures = {ex.submit(extract_article, u): u for u in test_urls}
    for f in as_completed(futures):
        u = futures[f]
        result = f.result()
        results[u] = result

for u in test_urls:
    r = results[u]
    if r:
        print(f"\n=== {r['title_clean'][:50]} ===")
        print(f"  methods: {r['n_methods']}, steps: {r['n_steps']}, tips: {'有' if r['tips'] else '无'}")
        for m in r['methods'][:2]:
            print(f"  {m['title'][:30]}: {len(m['steps'])} steps")
            if m['steps']:
                print(f"    first: {m['steps'][0][:80]}")
    else:
        print(f"\n=== FAILED ===")