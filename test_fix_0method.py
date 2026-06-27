"""测试修复：只下载之前0-method的31篇文章"""
import sys
sys.path.insert(0, '/mnt/models/CODE/data-download')
from download_wikihow_v2 import extract_article
import json

# URL列表：之前0-method的31篇
urls = [
    'https://zh.wikihow.com/%E5%81%9C%E7%94%A8Facebook%E8%B4%A6%E6%88%B7',
    'https://zh.wikihow.com/%E5%85%8B%E6%9C%8D%E5%AF%B9%E8%89%B2%E6%83%85%E7%89%87%E7%9A%84%E6%B2%89%E8%BF%B7%EF%BC%88%E9%9D%92%E5%B0%91%E5%B9%B4%EF%BC%89',
    'https://zh.wikihow.com/%E5%85%A5%E4%BE%B5%E7%BD%91%E7%AB%99',
    'https://zh.wikihow.com/%E5%88%A0%E9%99%A4Mac%E7%94%B5%E8%84%91%E4%B8%AD%E7%9A%84Cookies',
    'https://zh.wikihow.com/%E5%83%8F%E8%BE%BE%E8%8A%AC%E5%A5%87%E4%B8%80%E6%A0%B7%E6%80%9D%E8%80%83',
    'https://zh.wikihow.com/%E5%88%B6%E4%BD%9C%E9%9F%B3%E7%AE%B1',
    'https://zh.wikihow.com/%E4%BD%BF%E7%94%A8%E5%B9%BB%E7%81%AF%E7%89%87%E5%88%B6%E4%BD%9C%E7%94%B5%E8%84%91%E6%B8%B8%E6%88%8F',
    'https://zh.wikihow.com/%E5%8E%BB%E9%99%A4%E5%A1%91%E6%96%99%E7%9C%BC%E9%95%9C%E7%89%87%E4%B8%8A%E7%9A%84%E5%88%AE%E7%97%95',
    'https://zh.wikihow.com/%E5%8E%BB%E9%99%A4SD%E5%8D%A1%E7%9A%84%E5%86%99%E4%BF%9D%E6%8A%A4',
    'https://zh.wikihow.com/%E5%9C%A8%E9%81%87%E5%88%B0%E8%80%81%E8%99%8E%E6%97%B6%E5%B9%B8%E5%AD%98',
    'https://zh.wikihow.com/%E5%9C%A8-Microsoft-Outlook-%E4%B8%AD%E6%B7%BB%E5%8A%A0%E7%AD%BE%E5%90%8D',
    'https://zh.wikihow.com/%E5%9C%A8Minecraft-PE%EF%BC%88%E5%8F%A3%E8%A2%8B%E7%89%88%EF%BC%89%E4%B8%AD%E5%AE%89%E8%A3%85%E8%B4%A8%E6%9D%90%E5%8C%85',
    'https://zh.wikihow.com/%E5%9C%A8Reddit%E4%B8%8A%E8%8E%B7%E5%BE%97Karma',
    'https://zh.wikihow.com/%E5%87%BA%E8%BD%A8%E4%B9%8B%E5%90%8E%E9%87%8D%E6%96%B0%E8%8E%B7%E5%BE%97%E4%BC%B4%E4%BE%A3%E7%9A%84%E4%BF%A1%E4%BB%BB',
    'https://zh.wikihow.com/%E5%9C%A8iPhone%E4%B8%8A%E9%98%BB%E6%AD%A2%E6%88%90%E4%BA%BA%E5%86%85%E5%AE%B9',
    'https://zh.wikihow.com/%E5%9C%A8%E6%89%8B%E6%9C%BA%E4%B8%8A%E6%94%B9%E5%8F%98%E4%BD%A0%E7%9A%84Facebook%E6%84%9F%E6%83%85%E7%8A%B6%E6%80%81',
    'https://zh.wikihow.com/%E5%9C%A8Minecraft-PE%EF%BC%88%E5%8F%A3%E8%A2%8B%E7%89%88%EF%BC%89%E4%B8%AD%E5%AE%89%E8%A3%85Mods',
    'https://zh.wikihow.com/%E6%88%90%E4%B8%BA%E4%BC%98%E7%A7%80%E7%9A%84%E4%B8%BB%E6%8C%81%E4%BA%BA',
    'https://zh.wikihow.com/%E6%88%90%E4%B8%BA%E5%81%A5%E8%BA%AB%E6%A8%A1%E7%89%B9',
    'https://zh.wikihow.com/%E5%90%91%E7%94%B7%E5%AD%A9%E8%A1%A8%E8%BE%BE%E7%88%B1%E6%85%95%E4%B9%8B%E6%83%85',
    'https://zh.wikihow.com/%E6%8B%86%E4%BC%A4%E5%8F%A3%E7%BC%9D%E5%90%88%E7%BA%BF',
    'https://zh.wikihow.com/%E7%94%A8AdBlock%E9%99%A4%E5%8E%BBchrome%E6%B5%8F%E8%A7%88%E5%99%A8%E7%9A%84%E5%B9%BF%E5%91%8A',
    'https://zh.wikihow.com/%E6%96%B0%E5%BB%BABitmoji%E4%BA%BA%E7%89%A9',
    'https://zh.wikihow.com/%E6%A0%BC%E5%BC%8F%E5%8C%96%E7%A1%AC%E7%9B%98%E4%BB%A5%E4%BE%9BXbox-360%E4%BD%BF%E7%94%A8',
    'https://zh.wikihow.com/%E6%B6%88%E7%81%AD%E5%9C%B0%E9%BC%A0',
    'https://zh.wikihow.com/%E7%94%BB%E7%9C%BC%E5%A6%86',
    'https://zh.wikihow.com/%E7%9F%A5%E9%81%93%E4%B8%8B%E8%BD%BD%E7%9A%84%E4%B8%9C%E8%A5%BF%E6%98%AF%E5%90%A6%E5%AE%89%E5%85%A8',
    'https://zh.wikihow.com/%E7%BC%9D%E5%88%B6%E5%9D%87%E7%A0%81%E5%8C%85%E8%A3%99',
    'https://zh.wikihow.com/%E8%AE%A1%E7%AE%97%E9%97%B0%E5%B9%B4',
    'https://zh.wikihow.com/%E8%BF%90%E7%94%A8%E5%90%B8%E5%BC%95%E5%8A%9B%E6%B3%95%E5%88%99',
    'https://zh.wikihow.com/%E7%A7%8D%E6%A4%8D%E5%8C%BB%E7%94%A8%E5%A4%A7%E9%BA%BB',
]

import time
results = []
for u in urls:
    r = extract_article(u)
    results.append(r)
    time.sleep(0.5)

success = sum(1 for r in results if r)
total_methods = sum(r['n_methods'] for r in results if r)
total_steps = sum(r['n_steps'] for r in results if r)
has_tips = sum(1 for r in results if r and r.get('tips'))
has_warn = sum(1 for r in results if r and r.get('warnings'))

print(f"测试结果:")
print(f"  总计: {len(urls)}, 成功: {success}, 失败: {len(urls)-success}")
print(f"  总方法: {total_methods}, 总步骤: {total_steps}")
print(f"  有小提示: {has_tips}, 有警告: {has_warn}")
print()
for r in results:
    if r:
        print(f"  ✓ ({r['n_methods']}方法/{r['n_steps']}步) {r['title_clean'][:40]}")
        for m in r['methods'][:2]:
            print(f"       - {m['title'][:30]}: {len(m['steps'])}步")
    else:
        print(f"  ✗ {u[:60]}...")