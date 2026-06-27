# data-download

数据下载仓库。存放从各数据源下载原始数据的脚本。

## 目录结构

```
data-download/
├── *.py              # 各数据源下载脚本
├── run_full_download.sh  # 一键下载脚本
└── README.md
```

## 数据源

| 脚本 | 数据源 | 说明 |
|------|--------|------|
| baai_wiki.py | BAAI Wiki | BAAI 维基百科数据 |
| c4_download.py | C4 | Common Crawl C4 数据集 |
| c4_git_download.py | C4 (Git) | C4 Git 版本 |
| chinese-finweb.py | Chinese FinWeb | 中文金融网页数据 |
| dclm_donwload.py | DCLM | DataComp for Language Models |
| dclm-edu-download.py | DCLM-EDU | DCLM 教育数据子集 |
| ebooks-download.py | Ebooks | 电子书数据 |
| fineweb-edu_download.py | FineWeb-Edu | FineWeb 教育数据 |
| mapcc_download.py | MAP-CC | MAP Common Crawl |
| mnbvc_download.py | MNBVC | 中文新闻/百科/小说数据 |
| skypile_download.py | SkyPile | SkyPile 中文数据 |
| star_download.py | STAR | STAR 数据集 |
| thepile_download.py | The Pile | The Pile 数据集 |
| transfer_wudao.py | WuDao | WuDao 数据转换 |
| ultra-fineweb-l3.py | UltraFineWeb-L3 | UltraFineWeb L3 数据 |
| ultra-fineweb.py | UltraFineWeb | UltraFineWeb 数据 |
| yayi.py | Yayi | 雅意医疗数据 |
| wikihow_download_full | WikiHow | WikiHow 数据 |

## 使用方式

```bash
# 下载单个数据源
python baai_wiki.py

# 一键下载全部
bash run_full_download.sh
```

下载完成后，将原始数据上传到 HuggingFace 私有数据仓库：
```bash
hf upload {org}/pretrain-raw /path/to/raw_data --repo-type dataset --revision "v1.0-$(date +%Y%m%d)"
```

## 关联仓库

- data-clean: 数据清洗代码
- data-analysis (data-info): 数据分析代码
- model-management: 版本管理
