"""快速测试：并发下载5篇之前0-method文章"""
import sys, json, time, requests
from concurrent.futures import ThreadPoolExecutor, as_completed
from bs4 import BeautifulSoup
import re

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36'
}

def extract_article_v2(url):
    """复用 v2 修复后的提取逻辑"""
    try:
        r = requests.get(url, timeout=30, headers=HEADERS)
        r.raise_for_status()
    except:
        return None

    soup = BeautifulSoup(r.content, 'html.parser')
    title_tag = soup.find('title')
    title = re.sub(r'\s+', ' ', title_tag.text).strip() if title_tag else ""
    title_clean = re.sub(r'\s*[-–—]\s*wikiHow\s*$', '', title).strip()

    if 'quiz' in url.lower() or 'quiz' in title_clean.lower():
        return None

    methods = []
    mw = soup.find('div', class_='mw-parser-output')
    candidates = mw if mw else soup
    steps_sections = candidates.find_all('div', class_=lambda c: c and 'section' in c and 'sticky' in c if c else False)
    if not steps_sections:
        steps_sections = soup.find_all('div', class_=lambda c: c and 'steps' in c and 'section' in c if c else False)

    SKIP_SECTIONS = {'须知', '须知事项', '你需要什么', '小提示', '警告', '你可能还喜欢',
        '参考', '关于本wikiHow', '这篇文章对你有帮助吗', '有关 wikiHow',
        '特色指南文章', '热门指南文章', '相关文章', '步骤'}

    for sec in steps_sections:
        cls_str = ' '.join(sec.get('class', [])) if sec.get('class') else ''
        d_id = sec.get('id', '')
        if d_id in ('tips', 'warnings', 'intro', 'relatedwikihows', 'references', 'articleinfo', 'aboutthisarticle'):
            continue
        if 'before_steps_section' in cls_str:
            continue

        headline = sec.find('div', class_=lambda c: c and 'headline' in c if c else '')
        method_title = ""
        if headline:
            method_title = re.sub(r'\s+', ' ', headline.get_text(strip=True)).strip()
            method_title = re.sub(r'^(部分|方法)\d+', '', method_title)
            method_title = re.sub(r'(部分|章节)\s*\d+\s*的\s*\d+\s*[:：]?\s*', '', method_title)
            method_title = re.sub(r'方法\s*\d+\s*的\s*\d+\s*[:：]?\s*', '', method_title)
            method_title = re.sub(r'下载PDF文件', '', method_title).strip()

        if method_title and any(kw in method_title for kw in SKIP_SECTIONS):
            continue

        section_text_div = sec.find('div', class_='section_text')
        if not section_text_div:
            continue

        txt = section_text_div.get_text(strip=True)
        if not method_title:
            if re.search(r'\d+(?=[\.\)、])', txt):
                method_title = '步骤'
            else:
                continue

        steps = []
        step_items = section_text_div.find_all('li', recursive=True)
        if step_items:
            for li in step_items:
                st = re.sub(r'\s+', ' ', li.get_text(strip=True)).strip()
                st = re.sub(r'下载PDF文件', '', st).strip()
                if st and len(st) > 3:
                    steps.append(st)

        if steps:
            methods.append({'title': method_title, 'steps': steps})

    tips = ""
    tips_div = soup.find('div', id='tips')
    if tips_div:
        tips = re.sub(r'\s+', ' ', tips_div.get_text()).strip()
        tips = re.sub(r'^小提示\s*', '', tips)

    if not methods and not tips:
        return None

    n_steps = sum(len(m['steps']) for m in methods)
    return {'url': url, 'title_clean': title_clean, 'methods': methods, 'tips': tips,
            'n_methods': len(methods), 'n_steps': n_steps}

# 测试5篇之前的0-method文章
test_urls = [
    'https://zh.wikihow.com/%E5%81%9C%E7%94%A8Facebook%E8%B4%A6%E6%88%B7',
    'https://zh.wikihow.com/%E5%85%8B%E6%9C%8D%E5%AF%B9%E8%89%B2%E6%83%85%E7%89%87%E7%9A%84%E6%B2%89%E8%BF%B7%EF%BC%88%E9%9D%92%E5%B0%91%E5%B9%B4%EF%BC%89',
    'https://zh.wikihow.com/%E5%85%A5%E4%BE%B5%E7%BD%91%E7%AB%99',
    'https://zh.wikihow.com/%E5%88%A0%E9%99%A4Mac%E7%94%B5%E8%84%91%E4%B8%AD%E7%9A%84Cookies',
    'https://zh.wikihow.com/%E5%83%8F%E8%BE%BE%E8%8A%AC%E5%A5%87%E4%B8%80%E6%A0%B7%E6%80%9D%E8%80%83',
]

with ThreadPoolExecutor(max_workers=5) as ex:
    futures = {ex.submit(extract_article_v2, u): u for u in test_urls}
    for f in as_completed(futures):
        u = futures[f]
        result = f.result()
        if result:
            print(f"\n=== {result['title_clean'][:50]} ===")
            print(f"  方法: {result['n_methods']}, 步骤: {result['n_steps']}")
            print(f"  小提示: {'有' if result['tips'] else '无'}")
            for m in result['methods'][:3]:
                print(f"  [{m['title'][:20]}] {len(m['steps'])}步")
                if m['steps']:
                    print(f"    首步: {m['steps'][0][:80]}")
        else:
            print(f"\n=== FAILED: {u} ===")