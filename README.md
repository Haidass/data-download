# data-download

从 HuggingFace Hub 多节点并行下载原始数据集。支持数据集结构扫描、交互式节点选择、断点续传、下载验证。

## 快速开始

```bash
cd /mnt/models/CODE/data-download
python run.py configs/ultra_fineweb.yaml
```

就这一行。框架会自动: 扫描数据集结构 -> 显示子目录数和大小 -> 让你选择节点 -> 分配下载任务 -> 多节点并行下载 -> 验证完整性。

其他模式:

```bash
python run.py configs/ultra_fineweb.yaml --scan-only   # 只扫描看结构,不下载
python run.py configs/ultra_fineweb.yaml --skip-scan   # 跳过扫描直接下载(用上次结果)
python run.py configs/ultra_fineweb.yaml --resume       # 断点续传(跳过已下载文件)
python run.py configs/ultra_fineweb.yaml --nodes 0,2,4  # 指定节点编号(跳过交互选择)
```

## 工作流程

```
1. 加载YAML配置
       │
2. 扫描数据集 ──→ HF Hub API 查询文件列表
       │           显示: 子目录数、文件数、总大小、各子目录明细
       │
3. 选择节点 ───→ 交互选择(或config指定,或--nodes命令行指定)
       │           检查SSH可达性
       │
4. 分配任务 ───→ 按子目录或文件均分到各节点(大小均衡)
       │           显示下载方案,等待确认
       │
5. 并行下载 ───→ 各节点同时启动(SSH + python3)
       │           实时输出带节点前缀
       │           断点续传 + 无限重试
       │
6. 验证 ──────→ 检查文件完整性
                 生成 download_manifest.json
```

## 写一个新的下载任务

复制模板配置改路径就行:

```bash
cp configs/template.yaml configs/my_task.yaml
vim configs/my_task.yaml   # 改 repo_id、output、nodes
python run.py configs/my_task.yaml
```

## 配置文件说明

配置文件是纯参数,没有任何逻辑代码。完整字段如下:

```yaml
# ---- 数据集 ----
datasets:
  数据集名称:                    # 自定义名称
    repo_id: "org/dataset"      # HuggingFace 仓库ID
    repo_type: dataset           # dataset(默认) 或 model
    revision: main               # 分支/tag/commit
    patterns: []                 # 下载哪些文件(空=全部, 支持 glob 如 "data/zh/*")
    exclude: []                  # 排除哪些文件(支持 glob)

# ---- 输出 ----
output:
  base_dir: "/mnt/models/DATA_INIT"   # 下载根目录
  subdir:                             # 各数据集在base_dir下的子目录名
    数据集名称: "output-dir"

# ---- 下载 ----
download:
  endpoint: "https://hf-mirror.com"   # HF端点(镜像站)
  hf_transfer: true                    # 高速传输(需 pip install hf_transfer)
  max_workers: 8                       # 每节点并发线程数
  max_retries: 999                     # 失败重试次数
  retry_delay: 5                       # 重试间隔(秒)
  resume: true                         # 断点续传
  token: ""                            # HF Token(空=读环境变量HF_TOKEN)

# ---- 扫描 ----
scan:
  wait_confirm: true                   # 扫描后等待用户确认再下载

# ---- 节点 ----
nodes: []                              # 空=交互选择; 填写=直接使用
  # - host: "110.129.0.16"
  #   user: root
  #   alias: "gpu-server-02"
```

## 已有的配置模板

| 配置文件 | 数据集 | 说明 |
|---------|--------|------|
| `configs/template.yaml` | 通用模板 | 复制修改即可 |
| `configs/ultra_fineweb.yaml` | Ultra-FineWeb | 中文(303GB)+英文(2.5TB) |
| `configs/multi_mix.yaml` | fineweb-edu + CCI4 + DCLM | 多数据集混合下载 |
| `configs/starcoderdata.yaml` | StarCoderData | 92个语言子目录, 290GB |

## 仓库结构

```
data-download/
├── run.py                     # 主入口(所有框架逻辑都在这里)
├── configs/                   # 配置文件(你写的yaml放这里)
│   ├── template.yaml          # 通用模板
│   ├── ultra_fineweb.yaml     # Ultra-FineWeb
│   ├── multi_mix.yaml         # 多数据集混合
│   └── starcoderdata.yaml     # StarCoderData
├── *.py                       # 旧的独立下载脚本(保留参考)
├── .gitignore
└── README.md                  # 本文件
```

## 节点注册表

框架内置了8个已知节点。交互选择时会自动检查SSH可达性:

| 编号 | 别名 | IP | 磁盘 |
|------|------|-----|------|
| 0 | gpu-server-05 | 110.129.0.5 | 3.5TB |
| 1 | gpu-server-06 | 110.129.0.7 | 492GB |
| 2 | gpu-server-07 | 110.129.0.12 | 3.5TB |
| 3 | gpu-server-08 | 110.129.0.14 | 3.5TB |
| 4 | gpu-server-02 | 110.129.0.16 | 3.5TB |
| 5 | gpu-server-03 | 110.129.0.18 | 3.5TB |
| 6 | gpu-server-00 | 110.129.0.20 | 3.5TB |
| 7 | gpu-server-01 | 110.129.0.22 | 3.5TB |

在 `run.py` 的 `NODE_REGISTRY` 列表中修改。

## 输出文件

下载完成后输出目录结构:

```
output/base_dir/
├── dataset-output/
│   ├── data/                    # HF Hub原始目录结构
│   │   ├── file1.parquet
│   │   ├── file2.parquet
│   │   └── ...
│   └── ...
├── .download_logs/              # 下载日志
│   ├── download_gpu-server-02.py   # 生成的节点脚本
│   └── download_gpu-server-06.py
├── scan_result_<config>.json    # 扫描结果(文件列表+大小)
└── download_manifest.json       # 下载清单(状态+统计)
```

## 扫描结果示例

运行 `--scan-only` 看到的输出:

```
============================================================
扫描: ultrafineweb-zh
  仓库: openbmb/Ultra-FineWeb (dataset)
  分支: main
  过滤: ['data/ultrafineweb_zh/*']
============================================================
  正在查询HF Hub API...
  API返回 256 个文件
  patterns过滤后: 256 个文件

  --- ultrafineweb-zh 扫描结果 ---
  仓库: openbmb/Ultra-FineWeb
  总文件数: 256
  总大小: 303.2 GB
  子目录数: 1
  根目录文件: 0

  子目录                                  文件数          大小
  ---------------------------------------- -------- ------------
  data                                     256       303.2 GB
  ---------------------------------------- -------- ------------
  合计                                     256       303.2 GB
```

## 框架自动处理的事

你不需要关心的(run.py内部处理):

- **HF Hub API扫描**: 递归列出仓库所有文件,获取LFS文件大小,按子目录分组统计
- **节点可达性检查**: SSH连通性测试,显示可达/不可达状态
- **节点前置条件检查**: Docker容器运行状态、conda ms环境、huggingface_hub可用性、磁盘空间
- **任务均衡分配**: 多子目录按大小排序轮询分配,扁平结构按文件轮询,确保各节点下载量均衡
- **下载脚本生成**: 每个节点生成独立的Python脚本(在Docker容器verl的ms环境内运行)
- **Docker容器执行**: 本地docker exec,远程SSH+docker exec,自动激活CANN+conda ms+HF环境
- **并行执行**: 所有节点同时启动(Popen + threading),实时输出带节点前缀
- **断点续传**: snapshot_download的resume_download=True,中断后重跑自动跳过已下载文件
- **无限重试**: 网络中断自动重试(默认999次,每次间隔5秒)
- **下载验证**: 检查每个文件是否存在,统计缺失文件,生成manifest清单
- **扫描结果持久化**: 保存到JSON,支持--skip-scan/--resume复用

## 依赖

- **run.py 本身**: 只需 Python 3.8+ 和 PyYAML (主机已有)
- **各下载节点**: Docker容器 `verl` + conda `ms` 环境 (包含 huggingface_hub, hf_transfer)
- **SSH**: 主机到各节点的SSH免密登录

框架会在下载前检查每个节点的: SSH连通性、Docker容器状态、conda ms环境、huggingface_hub可用性、磁盘空间。任何一项不满足都会在下载前报错,不会等到下载中途才发现问题。

如果某节点的ms环境缺少huggingface_hub或hf_transfer:
```bash
docker exec verl bash -c 'source /root/miniconda3/etc/profile.d/conda.sh && conda activate ms && pip install huggingface_hub hf_transfer'
```

## 与 data-convert 的关系

```
数据流水线: data-download → data-clean → data-convert → 训练
                ↑                ↑             ↑
            下载原始数据      清洗过滤      转bin/idx格式
```

- **data-download** (本仓库): 从HF Hub下载原始parquet/jsonl数据
- **data-clean** (/mnt/models/CODE/data-clean/): 规则清洗、去重、PPL过滤
- **data-convert** (/mnt/models/CODE/data-convert/): 转Megatron bin/idx格式

三个工具都采用相同的框架结构: YAML配置 + 单一run.py入口 + configs/目录 + README.md。

## 常见问题

**Q: 扫描提示"API返回0个文件"**
A: 检查repo_id是否正确,revision是否存在。某些私有数据集需要token。

**Q: 下载节点报"401 Client Error"**
A: 数据集需要授权。在config的download.token填入HF Token,或设置环境变量HF_TOKEN。

**Q: 镜像站下载很慢**
A: 调整max_workers(镜像站推荐4-8),关闭hf_transfer(某些镜像站不兼容)。对于大文件多的数据集,hf_transfer=true通常更快。

**Q: 中断后如何继续**
A: 直接用 --resume 重跑。框架会加载上次扫描结果,跳过已下载文件,只下载缺失部分。

**Q: 如何只下载部分子目录**
A: 在config的patterns里指定,如 `patterns: ["data/zh/*"]`。扫描和下载都只处理匹配的文件。
