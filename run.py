#!/usr/bin/env python3
"""
data-download 主入口

用法:
  python run.py <config.yaml>              # 完整流程: 扫描->选节点->确认->多节点下载->验证
  python run.py <config.yaml> --scan-only  # 仅扫描数据集结构(子目录数/大小),不下载
  python run.py <config.yaml> --skip-scan  # 跳过扫描直接下载(使用上次扫描结果)
  python run.py <config.yaml> --resume     # 增量续传(跳过已下载文件)
  python run.py <config.yaml> --nodes 1,3  # 指定节点编号(跳过交互选择)

配置文件示例见 configs/ 目录。
"""
import argparse
import json
import os
import sys
import time
import subprocess
import threading
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime
from collections import defaultdict

# ============================================================================
# 配置加载
# ============================================================================

def load_config(yaml_path):
    """加载YAML配置文件并校验。"""
    import yaml
    with open(yaml_path) as f:
        cfg = yaml.safe_load(f)
    cfg["_config_path"] = os.path.abspath(yaml_path)
    cfg["_config_name"] = os.path.splitext(os.path.basename(yaml_path))[0]
    _validate(cfg)
    return cfg

def _validate(cfg):
    assert "datasets" in cfg, "配置缺少 datasets"
    assert "output" in cfg, "配置缺少 output"
    assert "output" in cfg and "base_dir" in cfg["output"], "output 缺少 base_dir"

    # 默认值
    cfg.setdefault("download", {})
    cfg["download"].setdefault("endpoint", "https://hf-mirror.com")
    cfg["download"].setdefault("hf_transfer", True)
    cfg["download"].setdefault("max_workers", 8)
    cfg["download"].setdefault("max_retries", 999)
    cfg["download"].setdefault("retry_delay", 5)
    cfg["download"].setdefault("resume", True)
    cfg["download"].setdefault("token", os.environ.get("HF_TOKEN", ""))

    cfg.setdefault("scan", {})
    cfg["scan"].setdefault("wait_confirm", True)

    cfg.setdefault("nodes", [])

    # 运行环境(Docker容器)
    cfg.setdefault("runtime", {})
    cfg["runtime"].setdefault("docker", "verl")
    cfg["runtime"].setdefault("log_dir", "/mnt/data1/logs/download")

    # 校验每个数据集
    for ds_name, ds_cfg in cfg["datasets"].items():
        assert "repo_id" in ds_cfg, f"数据集 {ds_name} 缺少 repo_id"
        ds_cfg.setdefault("repo_type", "dataset")
        ds_cfg.setdefault("revision", "main")
        ds_cfg.setdefault("patterns", [])
        ds_cfg.setdefault("exclude", [])
        # output subdir 默认用数据集名
        if "subdir" not in cfg["output"]:
            cfg["output"]["subdir"] = {}
        cfg["output"]["subdir"].setdefault(ds_name, ds_name)

# ============================================================================
# HF Hub API 扫描
# ============================================================================

def _hf_api_get(url, timeout=30, return_headers=False):
    """发起HTTP GET请求,返回JSON。仅用stdlib,不依赖requests。
    return_headers=True时同时返回响应头(用于分页)。"""
    req = urllib.request.Request(url, headers={"User-Agent": "data-download/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        if return_headers:
            return data, dict(resp.headers)
        return data

def _extract_next_cursor(link_header):
    """从HTTP Link header中提取next页的cursor值。
    Link格式: <url?cursor=xxx>; rel="next", <url>; rel="prev"
    """
    if not link_header:
        return None
    import re
    # 匹配 rel="next" 的 link,提取 cursor 参数
    match = re.search(r'<[^>]*cursor=([^&>;]+)[^>]*>;\s*rel="next"', link_header)
    if match:
        return match.group(1)
    # 也可能是 rel=next (无引号)
    match = re.search(r'<[^>]*cursor=([^&>;]+)[^>]*>;\s*rel=next', link_header)
    if match:
        return match.group(1)
    return None

def _hf_list_tree(repo_id, repo_type, revision, endpoint, path=""):
    """
    递归列出HF Hub仓库的所有文件。
    返回 [{"path": "...", "size": N}, ...]

    使用 /api/{repo_type}s/{repo_id}/tree/{revision}/{path}?recursive=true
    支持cursor分页(大型仓库单次返回有限,需翻页)。
    如果recursive不可用,回退到逐级目录扫描。
    """
    api_type = "datasets" if repo_type == "dataset" else "models"
    base_url = f"{endpoint}/api/{api_type}/{repo_id}/tree/{revision}"
    if path:
        base_url += f"/{path}"
    base_url += "?recursive=true"

    try:
        all_files = []
        cursor = None
        page = 0

        while True:
            url = base_url
            if cursor:
                url += f"&cursor={cursor}"

            page += 1
            data, headers = _hf_api_get(url, timeout=60, return_headers=True)

            if not data or not isinstance(data, list):
                break

            for item in data:
                if item.get("type") == "file":
                    size = item.get("size", 0)
                    if size == 0 and "lfs" in item:
                        size = item["lfs"].get("size", 0)
                    all_files.append({"path": item["path"], "size": size})

            # 检查是否有下一页(Link header中的rel="next")
            link_header = headers.get("Link", "") or headers.get("link", "")
            next_cursor = _extract_next_cursor(link_header)
            if next_cursor and next_cursor != cursor:
                cursor = next_cursor
                if page % 5 == 0:
                    print(f"  ... 已获取 {len(all_files)} 个文件 (第{page}页)")
            else:
                break

        if all_files:
            return all_files
    except Exception as e:
        print(f"  [WARN] recursive扫描失败({e}),回退到逐级目录扫描...")

    # 回退: 逐级目录递归扫描 (兼容旧API)
    return _hf_list_tree_recursive(repo_id, repo_type, revision, endpoint, path)

def _hf_list_tree_recursive(repo_id, repo_type, revision, endpoint, root=""):
    """逐级递归扫描目录。"""
    api_type = "datasets" if repo_type == "dataset" else "models"
    all_files = []

    def _recurse(path):
        url = f"{endpoint}/api/{api_type}/{repo_id}/tree/{revision}"
        if path:
            url += f"/{path}"

        try:
            data = _hf_api_get(url, timeout=30)
        except Exception as e:
            print(f"  [WARN] 扫描 {path} 失败: {e}")
            return

        for item in data:
            if item.get("type") == "file":
                size = item.get("size", 0)
                if size == 0 and "lfs" in item:
                    size = item["lfs"].get("size", 0)
                all_files.append({"path": item["path"], "size": size})
            elif item.get("type") == "directory":
                _recurse(item["path"])

    _recurse(root)
    return all_files

def scan_dataset(ds_name, ds_cfg, download_cfg):
    """
    扫描单个数据集: 获取文件列表,按子目录分组,计算总大小。
    返回:
    {
        "repo_id": "...",
        "files": [{"path": "...", "size": N}, ...],
        "total_size": N,
        "total_files": N,
        "subdirs": {"subdir1": {"files": N, "size": N}, ...},
        "top_level_files": N,  # 根目录下的文件数
    }
    """
    repo_id = ds_cfg["repo_id"]
    repo_type = ds_cfg.get("repo_type", "dataset")
    revision = ds_cfg.get("revision", "main")
    endpoint = download_cfg.get("endpoint", "https://hf-mirror.com")
    patterns = ds_cfg.get("patterns", [])
    exclude = ds_cfg.get("exclude", [])

    print(f"\n{'='*60}")
    print(f"扫描: {ds_name}")
    print(f"  仓库: {repo_id} ({repo_type})")
    print(f"  分支: {revision}")
    if patterns:
        print(f"  过滤: {patterns}")
    print(f"{'='*60}")

    # 获取全量文件列表
    print(f"  正在查询HF Hub API...")
    scan_path = ""
    if patterns and len(patterns) == 1:
        # 如果只有一个pattern且是目录前缀,直接扫描该目录
        p = patterns[0]
        if p.endswith("/*") or p.endswith("/**"):
            scan_path = p.rstrip("/*").rstrip("/")
            if scan_path == "":
                scan_path = ""

    files = _hf_list_tree(repo_id, repo_type, revision, endpoint, scan_path)
    print(f"  API返回 {len(files)} 个文件")

    # 应用 patterns 过滤
    if patterns:
        files = _filter_by_patterns(files, patterns)
        print(f"  patterns过滤后: {len(files)} 个文件")

    # 应用 exclude 过滤
    if exclude:
        files = _filter_exclude(files, exclude)
        print(f"  exclude过滤后: {len(files)} 个文件")

    # 按子目录分组
    subdirs = defaultdict(lambda: {"files": 0, "size": 0})
    top_level_files = 0
    total_size = 0

    for f in files:
        path = f["path"]
        size = f["size"]
        total_size += size

        # 提取顶级目录
        parts = path.split("/")
        if len(parts) == 1:
            top_level_files += 1
        else:
            subdir = parts[0]
            subdirs[subdir]["files"] += 1
            subdirs[subdir]["size"] += size

    result = {
        "repo_id": repo_id,
        "repo_type": repo_type,
        "revision": revision,
        "files": files,
        "total_size": total_size,
        "total_files": len(files),
        "subdirs": dict(subdirs),
        "top_level_files": top_level_files,
    }

    _print_dataset_scan(ds_name, result)
    return result

def _filter_by_patterns(files, patterns):
    """按glob pattern过滤文件列表。"""
    import fnmatch
    result = []
    for f in files:
        path = f["path"]
        for pattern in patterns:
            # 支持 "dir/*" 和 "dir/**" 等
            if fnmatch.fnmatch(path, pattern) or fnmatch.fnmatch(path, pattern.rstrip("/*") + "/*"):
                result.append(f)
                break
            # 也匹配目录前缀
            prefix = pattern.rstrip("/*").rstrip("/")
            if prefix and path.startswith(prefix + "/"):
                result.append(f)
                break
    return result

def _filter_exclude(files, exclude):
    """排除匹配exclude pattern的文件。"""
    import fnmatch
    result = []
    for f in files:
        path = f["path"]
        excluded = False
        for pattern in exclude:
            if fnmatch.fnmatch(path, pattern) or fnmatch.fnmatch(path, pattern.rstrip("/*") + "/*"):
                excluded = True
                break
            prefix = pattern.rstrip("/*").rstrip("/")
            if prefix and path.startswith(prefix + "/"):
                excluded = True
                break
        if not excluded:
            result.append(f)
    return result

def _format_size(size_bytes):
    """将字节数格式化为人类可读字符串。"""
    if size_bytes == 0:
        return "0 B"
    units = ["B", "KB", "MB", "GB", "TB", "PB"]
    size = float(size_bytes)
    idx = 0
    while size >= 1024 and idx < len(units) - 1:
        size /= 1024
        idx += 1
    if idx <= 1:
        return f"{size:.0f} {units[idx]}"
    return f"{size:.1f} {units[idx]}"

def _print_dataset_scan(ds_name, result):
    """打印单个数据集的扫描结果。"""
    total_size = result["total_size"]
    total_files = result["total_files"]
    subdirs = result["subdirs"]
    top_level = result["top_level_files"]

    print(f"\n  --- {ds_name} 扫描结果 ---")
    print(f"  仓库: {result['repo_id']}")
    print(f"  总文件数: {total_files}")
    print(f"  总大小: {_format_size(total_size)}")
    print(f"  子目录数: {len(subdirs)}")
    print(f"  根目录文件: {top_level}")

    if subdirs:
        print(f"\n  {'子目录':<40} {'文件数':>8} {'大小':>12}")
        print(f"  {'-'*40} {'-'*8} {'-'*12}")
        for sd_name in sorted(subdirs.keys()):
            sd = subdirs[sd_name]
            print(f"  {sd_name:<40} {sd['files']:>8} {_format_size(sd['size']):>12}")
        print(f"  {'-'*40} {'-'*8} {'-'*12}")
        print(f"  {'合计':<40} {total_files:>8} {_format_size(total_size):>12}")
    elif top_level > 0:
        print(f"\n  (无子目录,所有{top_level}个文件在根目录)")

# ============================================================================
# 扫描结果展示
# ============================================================================

def _print_scan_summary(scan_results):
    """打印所有数据集的扫描汇总。"""
    print(f"\n{'='*60}")
    print("扫描汇总")
    print(f"{'='*60}")

    grand_total_size = 0
    grand_total_files = 0

    print(f"\n  {'数据集':<30} {'文件数':>8} {'大小':>12} {'子目录':>6}")
    print(f"  {'-'*30} {'-'*8} {'-'*12} {'-'*6}")

    for ds_name, result in scan_results.items():
        size = result["total_size"]
        files = result["total_files"]
        nsubdirs = len(result["subdirs"])
        grand_total_size += size
        grand_total_files += files
        print(f"  {ds_name:<30} {files:>8} {_format_size(size):>12} {nsubdirs:>6}")

    print(f"  {'-'*30} {'-'*8} {'-'*12} {'-'*6}")
    print(f"  {'合计':<30} {grand_total_files:>8} {_format_size(grand_total_size):>12}")
    print()

# ============================================================================
# 节点选择
# ============================================================================

# 节点注册表: 用户可以在这里添加已知节点,也可以在config的nodes里定义
NODE_REGISTRY = [
    {"host": "110.129.0.5",  "user": "root", "alias": "gpu-server-05", "disk": "3.5TB"},
    {"host": "110.129.0.7",  "user": "root", "alias": "gpu-server-06", "disk": "492GB"},
    {"host": "110.129.0.12", "user": "root", "alias": "gpu-server-07", "disk": "3.5TB"},
    {"host": "110.129.0.14", "user": "root", "alias": "gpu-server-08", "disk": "3.5TB"},
    {"host": "110.129.0.16", "user": "root", "alias": "gpu-server-02", "disk": "3.5TB"},
    {"host": "110.129.0.18", "user": "root", "alias": "gpu-server-03", "disk": "3.5TB"},
    {"host": "110.129.0.20", "user": "root", "alias": "gpu-server-00", "disk": "3.5TB"},
    {"host": "110.129.0.22", "user": "root", "alias": "gpu-server-01", "disk": "3.5TB"},
]

def _select_nodes(cfg, node_indices=None):
    """
    交互式选择下载节点。
    如果config里有nodes,直接使用;否则从NODE_REGISTRY选择。
    如果node_indices不为None(命令行--nodes指定),跳过交互。
    """
    config_nodes = cfg.get("nodes", [])

    if config_nodes and not node_indices:
        # config里已有nodes,直接用
        print(f"\n  使用配置中的 {len(config_nodes)} 个节点:")
        for i, n in enumerate(config_nodes):
            print(f"    [{i}] {n['alias']} ({n['host']})")
        return config_nodes

    # 从注册表选择
    if node_indices:
        # 命令行指定
        selected = []
        for idx in node_indices:
            if 0 <= idx < len(NODE_REGISTRY):
                selected.append(NODE_REGISTRY[idx])
            else:
                print(f"  [WARN] 节点编号 {idx} 超出范围(0-{len(NODE_REGISTRY)-1})")
        if not selected:
            print("  [ERROR] 未选择任何有效节点")
            sys.exit(1)
        return selected

    # 交互式选择
    print(f"\n{'='*60}")
    print("选择下载节点")
    print(f"{'='*60}")
    print(f"\n  可用节点:")
    print(f"  {'编号':>4}  {'别名':<20} {'IP':<16} {'磁盘':<10} {'状态':<8}")
    print(f"  {'-'*4}  {'-'*20} {'-'*16} {'-'*10} {'-'*8}")

    # 检查节点可达性
    node_status = []
    for i, node in enumerate(NODE_REGISTRY):
        ok, status = _check_node(node["host"], node["user"])
        node_status.append(ok)
        mark = "✓" if ok else "✗"
        print(f"  [{i:>2}]  {node['alias']:<20} {node['host']:<16} {node['disk']:<10} {mark} {status}")

    print(f"\n  请选择节点编号,用逗号分隔(如: 0,2,4)")
    print(f"  输入 a 选择所有可达节点")
    print(f"  输入 q 取消")

    while True:
        ans = input("  > ").strip().lower()
        if ans == "q":
            print("用户取消。")
            sys.exit(0)
        if ans == "a":
            selected = [NODE_REGISTRY[i] for i in range(len(NODE_REGISTRY)) if node_status[i]]
            if not selected:
                print("  没有可达节点!")
                continue
            break
        try:
            indices = [int(x.strip()) for x in ans.split(",")]
            selected = []
            for idx in indices:
                if 0 <= idx < len(NODE_REGISTRY):
                    if node_status[idx]:
                        selected.append(NODE_REGISTRY[idx])
                    else:
                        print(f"  [WARN] 节点 [{idx}] 不可达,跳过")
                else:
                    print(f"  [WARN] 节点编号 {idx} 超出范围")
            if selected:
                break
            print("  请选择至少一个有效节点。")
        except ValueError:
            print("  无效输入,请输入数字编号(如: 0,2,4)")

    print(f"\n  已选择 {len(selected)} 个节点:")
    for n in selected:
        print(f"    {n['alias']} ({n['host']})")

    return selected

def _check_node(host, user="root"):
    """检查节点SSH可达性。"""
    try:
        r = subprocess.run(
            ["ssh", "-o", "ConnectTimeout=5", "-o", "StrictHostKeyChecking=no",
             f"{user}@{host}", "echo ok"],
            capture_output=True, text=True, timeout=10
        )
        if r.returncode == 0 and "ok" in r.stdout:
            return True, "可达"
        return False, "不可达"
    except Exception:
        return False, "超时"

def _get_disk_avail(path, host="localhost", user="root"):
    """获取路径所在磁盘的可用空间。"""
    if host == "localhost" or host == _local_ip():
        r = subprocess.run(["df", "-h", path], capture_output=True, text=True, timeout=10)
    else:
        r = subprocess.run(
            ["ssh", "-o", "ConnectTimeout=5", f"{user}@{host}", f"df -h {path}"],
            capture_output=True, text=True, timeout=10
        )
    if r.returncode == 0:
        lines = r.stdout.strip().split("\n")
        if len(lines) >= 2:
            parts = lines[-1].split()
            if len(parts) >= 4:
                return parts[3]
    return "未知"

def _local_ip():
    """获取本机IP。"""
    try:
        r = subprocess.run(["hostname", "-I"], capture_output=True, text=True)
        return r.stdout.strip().split()[0]
    except Exception:
        return ""

# ============================================================================
# Docker容器环境 (与 data-convert 一致)
# ============================================================================

# Docker容器内激活ms环境的一行命令(固定不变,用户不需要关心)
_DOCKER_ENV = (
    "source /usr/local/Ascend/cann/ascend-toolkit/set_env.sh && "
    "export LD_LIBRARY_PATH=/usr/local/Ascend/driver/lib64/driver:"
    "/usr/local/Ascend/driver/lib64:$LD_LIBRARY_PATH && "
    "source /root/miniconda3/etc/profile.d/conda.sh && "
    "conda activate ms && "
    "export TORCH_DEVICE_BACKEND_AUTOLOAD=0 && "
    "export HOME=/mnt/models && "
    "export HF_HOME=/mnt/models/huggingface_cache && "
    "export HF_DATASETS_CACHE=/mnt/models/huggingface_cache && "
    "export XDG_CACHE_HOME=/mnt/models/.cache"
)

def check_node_prerequisites(node, rt, out_base):
    """
    检查节点前置条件: SSH/Docker容器/conda ms/挂载/磁盘空间。
    返回 (all_ok, [(check_name, ok, detail)])。
    """
    host = node["host"]
    user = node["user"]
    container = rt["docker"]
    is_local = (host == "localhost" or host == _local_ip())

    def _ssh_cmd(cmd_str):
        if is_local:
            r = subprocess.run(["bash", "-c", cmd_str], capture_output=True, text=True, timeout=15)
        else:
            r = subprocess.run(
                ["ssh", "-o", "ConnectTimeout=5", "-o", "StrictHostKeyChecking=no", f"{user}@{host}", cmd_str],
                capture_output=True, text=True, timeout=15
            )
        return r.returncode, r.stdout.strip()

    def _docker_cmd(cmd_str):
        return _ssh_cmd(f"docker exec {container} bash -c '{cmd_str}'")

    checks = []

    # 1. SSH连通性
    rc, out = _ssh_cmd("echo ok")
    if rc != 0:
        return False, [("SSH", False, "不可达")]
    checks.append(("SSH", True, "OK"))

    # 2. Docker容器运行状态
    rc, out = _ssh_cmd(f"docker inspect -f '{{{{.State.Running}}}}' {container}")
    if rc != 0 or out != "true":
        _ssh_cmd(f"docker start {container}")
        time.sleep(2)
        rc, out = _ssh_cmd(f"docker inspect -f '{{{{.State.Running}}}}' {container}")
    if rc != 0 or out != "true":
        checks.append(("Docker", False, f"容器{container}未运行且无法启动"))
        return False, checks
    checks.append(("Docker", True, f"容器{container}运行中"))

    # 3. conda ms环境(必须包含huggingface_hub/hf_transfer)
    rc, out = _docker_cmd("test -d /root/miniconda3/envs/ms && echo OK")
    if rc != 0 or "OK" not in out:
        checks.append(("conda ms", False, "缺少conda ms环境"))
    else:
        # 检查huggingface_hub是否在ms环境里(用双引号避免shell引号冲突)
        rc2, out2 = _docker_cmd(
            'source /root/miniconda3/etc/profile.d/conda.sh && conda activate ms && '
            'python3 -c "import huggingface_hub; print(huggingface_hub.__version__)"'
        )
        if rc2 != 0 or not out2.strip():
            checks.append(("huggingface_hub", False, "ms环境缺少huggingface_hub(需pip install)"))
        else:
            checks.append(("huggingface_hub", True, f"v{out2.strip()}"))

    # 4. 挂载目录
    rc, out = _docker_cmd("test -d /mnt/models && echo OK")
    if "OK" not in out:
        checks.append(("挂载", False, "/mnt/models未挂载到容器"))
    else:
        checks.append(("挂载", True, "/mnt/models已挂载"))

    # 5. 输出目录磁盘空间
    output_avail = _get_disk_avail(out_base, host, user)
    checks.append(("输出空间", True, f"{output_avail} [{out_base}]"))

    all_ok = all(ok for _, ok, _ in checks)
    return all_ok, checks

# ============================================================================
# 下载任务分配
# ============================================================================

def _split_tasks(scan_results, selected_nodes, cfg):
    """
    将下载任务分配到各节点。
    策略:
    1. 如果数据集有多个子目录,按子目录分配(尽量均衡)
    2. 如果数据集是扁平结构,按文件均分(轮询)
    3. 多数据集时,交替分配以均衡

    返回: {host: [{"ds_name": ..., "files": [...], "patterns": [...], "total_size": N}]}
    """
    n_nodes = len(selected_nodes)
    node_tasks = {n["host"]: [] for n in selected_nodes}

    for ds_name, result in scan_results.items():
        files = result["files"]
        subdirs = result["subdirs"]

        if subdirs and len(subdirs) > 1:
            # 按子目录分配: 按大小排序,轮询分配到各节点
            subdir_list = sorted(subdirs.items(), key=lambda x: -x[1]["size"])
            node_files = [[] for _ in range(n_nodes)]
            node_sizes = [0] * n_nodes

            for sd_name, sd_info in subdir_list:
                # 分配给当前文件最少的节点
                min_idx = node_sizes.index(min(node_sizes))
                sd_files = [f for f in files if f["path"].startswith(sd_name + "/")]
                node_files[min_idx].extend(sd_files)
                node_sizes[min_idx] += sd_info["size"]

            for i, node in enumerate(selected_nodes):
                if node_files[i]:
                    node_tasks[node["host"]].append({
                        "ds_name": ds_name,
                        "files": node_files[i],
                        "total_size": node_sizes[i],
                    })
        else:
            # 扁平结构: 轮询分配文件
            node_files = [[] for _ in range(n_nodes)]
            node_sizes = [0] * n_nodes
            for i, f in enumerate(files):
                idx = i % n_nodes
                node_files[idx].append(f)
                node_sizes[idx] += f["size"]

            for i, node in enumerate(selected_nodes):
                if node_files[i]:
                    node_tasks[node["host"]].append({
                        "ds_name": ds_name,
                        "files": node_files[i],
                        "total_size": node_sizes[i],
                    })

    return node_tasks

def _group_files_by_subdir(files):
    """将文件列表按顶级子目录分组,返回 [(subdir, [files], size), ...]。"""
    groups = defaultdict(lambda: {"files": [], "size": 0})
    root_files = []
    root_size = 0

    for f in files:
        path = f["path"]
        parts = path.split("/")
        if len(parts) == 1:
            root_files.append(f)
            root_size += f["size"]
        else:
            subdir = parts[0]
            groups[subdir]["files"].append(f)
            groups[subdir]["size"] += f["size"]

    result = []
    # 先子目录(按大小降序),再根目录文件
    for sd_name in sorted(groups.keys(), key=lambda x: -groups[x]["size"]):
        result.append((sd_name, groups[sd_name]["files"], groups[sd_name]["size"]))
    if root_files:
        result.append(("(根目录)", root_files, root_size))
    return result

def _print_file_range(flist, indent="  ", show_basename=False):
    """打印文件名列表。少于等于5个全显示,否则显示首尾范围。"""
    def _fmt(p):
        return os.path.basename(p) if show_basename else p

    if len(flist) <= 5:
        for fp in flist:
            print(f"{indent}{_fmt(fp)}")
    else:
        for fp in flist[:3]:
            print(f"{indent}{_fmt(fp)}")
        print(f"{indent}... ({len(flist) - 5}个文件省略)")
        for fp in flist[-2:]:
            print(f"{indent}{_fmt(fp)}")

def _print_download_plan(cfg, node_tasks, selected_nodes):
    """打印下载方案,等待用户确认。显示每个节点分配到的子目录明细。"""
    out_base = cfg["output"]["base_dir"]

    print(f"\n{'='*60}")
    print("下载方案")
    print(f"{'='*60}")
    print(f"  并行模式: {len(selected_nodes)}个节点同时下载")
    print(f"  输出目录: {out_base}")

    total_download = 0
    warnings = []

    for node in selected_nodes:
        host = node["host"]
        tasks = node_tasks.get(host, [])
        if not tasks:
            continue

        node_size = sum(t["total_size"] for t in tasks)
        node_files = sum(len(t["files"]) for t in tasks)
        total_download += node_size

        # 检查磁盘空间
        disk_avail = _get_disk_avail(out_base, host, node["user"])

        print(f"\n  {node['alias']} ({host}):")
        print(f"    磁盘可用: {disk_avail} [{out_base}]")
        print(f"    分配: {len(tasks)}个数据集, {node_files}个文件, 共{_format_size(node_size)}")

        for t in tasks:
            ds_out = cfg["output"]["subdir"].get(t["ds_name"], t["ds_name"])
            print(f"    ├─ {t['ds_name']} -> {ds_out}/: {len(t['files'])}文件, {_format_size(t['total_size'])}")

            # 按子目录分组显示明细
            subgroups = _group_files_by_subdir(t["files"])
            if len(subgroups) == 1 and subgroups[0][0] == "(根目录)":
                # 无子目录的扁平结构: 显示文件名范围
                flist = sorted([f["path"] for f in t["files"]])
                _print_file_range(flist, indent="    │   ")
            elif len(subgroups) == 1 and len(subgroups[0][1]) > 10:
                # 只有一个子目录但文件很多: 显示子目录+文件名范围
                sd_name, sd_files, sd_size = subgroups[0]
                print(f"    │   {sd_name}/: {len(sd_files)}文件, {_format_size(sd_size)}")
                flist = sorted([f["path"] for f in sd_files])
                _print_file_range(flist, indent="    │     ", show_basename=True)
            else:
                # 有多个子目录: 逐个显示
                for sd_name, sd_files, sd_size in subgroups:
                    if len(sd_files) <= 5:
                        print(f"    │   {sd_name}/: {len(sd_files)}文件, {_format_size(sd_size)}")
                        for f in sorted(sd_files, key=lambda x: x["path"]):
                            print(f"    │     {os.path.basename(f['path'])}")
                    else:
                        print(f"    │   {sd_name}/: {len(sd_files)}文件, {_format_size(sd_size)}")

    print(f"\n  总下载量: {_format_size(total_download)}")

    if warnings:
        print(f"\n  ⚠ 警告:")
        for w in warnings:
            print(f"    - {w}")

    if cfg["scan"].get("wait_confirm", True):
        ans = input("\n确认开始下载? [y/N]: ")
        if ans.lower() != "y":
            print("用户取消。")
            sys.exit(0)

# ============================================================================
# 下载执行
# ============================================================================

def launch_downloads(cfg, node_tasks, selected_nodes):
    """在所有节点的Docker容器(verl/ms环境)内并行启动下载。"""
    rt = cfg["runtime"]
    container = rt["docker"]
    download_cfg = cfg["download"]
    out_base = cfg["output"]["base_dir"]
    log_dir = rt.get("log_dir", "/mnt/data1/logs/download")
    os.makedirs(log_dir, exist_ok=True)

    endpoint = download_cfg.get("endpoint", "https://hf-mirror.com")
    hf_transfer = download_cfg.get("hf_transfer", True)

    # 构造容器内环境变量(在_DOCKER_ENV基础上追加HF下载相关)
    hf_env = (
        f'export HF_ENDPOINT="{endpoint}" && '
        f'export HF_HUB_ENABLE_HF_TRANSFER="{"1" if hf_transfer else "0"}"'
    )

    total_start = time.time()

    # 为每个节点生成下载脚本并同时在Docker容器内启动
    node_procs = []

    for node in selected_nodes:
        host = node["host"]
        tasks = node_tasks.get(host, [])
        if not tasks:
            continue

        script = _gen_node_script(cfg, tasks, node)
        script_path = os.path.join(log_dir, f"download_{node['alias']}.py")
        with open(script_path, "w") as f:
            f.write(script)

        print(f"启动 {node['alias']} ({host}): {len(tasks)}个数据集...")

        # 容器内脚本路径
        container_script = f"/tmp/download_{node['alias']}.py"

        if host == "localhost" or host == _local_ip():
            # 本地: docker cp + docker exec
            subprocess.run(
                ["docker", "cp", script_path, f"{container}:{container_script}"],
                timeout=30
            )
            cmd = (
                f"docker exec {container} bash -c '"
                f"{_DOCKER_ENV} && {hf_env} && "
                f"python3 -u {container_script}"
                f"'"
            )
            p = subprocess.Popen(
                ["bash", "-c", cmd],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
            )
        else:
            # 远程: SCP + SSH + docker cp + docker exec
            remote_script = f"/tmp/download_{node['alias']}.py"
            subprocess.run(
                ["scp", "-o", "StrictHostKeyChecking=no", script_path, f"{node['user']}@{host}:{remote_script}"],
                timeout=30
            )
            # 先docker cp拷进容器,再docker exec运行
            ssh_cmd = (
                f"docker cp {remote_script} {container}:{container_script} && "
                f"docker exec {container} bash -c '"
                f"{_DOCKER_ENV} && {hf_env} && "
                f"python3 -u {container_script}"
                f"'"
            )
            p = subprocess.Popen(
                ["ssh", "-o", "ConnectTimeout=10", "-o", "StrictHostKeyChecking=no",
                 f"{node['user']}@{host}", ssh_cmd],
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
            )

        node_procs.append([node, p, [], script_path])

    # 用线程同时读取所有节点的实时输出
    def _read_node_output(np):
        node, p, output_lines, _ = np
        prefix = f"[{node['alias']}]"
        for line in p.stdout:
            line_str = line.rstrip("\n")
            # 过滤进度条(含\r的行)
            if '\r' in line_str:
                if '%' in line_str:
                    parts = line_str.split('\r')
                    last = parts[-1].strip()
                    if last:
                        print(f"{prefix} {last}", flush=True)
                continue
            if line_str.strip():
                print(f"{prefix} {line_str}", flush=True)
            output_lines.append(line_str)

    threads = []
    for np in node_procs:
        t = threading.Thread(target=_read_node_output, args=(np,))
        t.start()
        threads.append(t)

    for t in threads:
        t.join()

    # 收集结果
    results = []
    for node, p, output_lines, script_path in node_procs:
        p.wait()
        success = (p.returncode == 0)
        results.append((node, success, p.returncode, output_lines))

    total_time = time.time() - total_start

    # 汇报结果
    print(f"\n{'='*60}")
    print(f"下载完成! 耗时: {total_time:.0f}秒 ({total_time/60:.1f}分钟)")
    print(f"{'='*60}")

    all_ok = True
    for node, success, rc, output_lines in results:
        status = "成功" if success else f"失败(exit={rc})"
        print(f"  {node['alias']} ({node['host']}): {status}")
        if output_lines:
            for line in output_lines[-3:]:
                if line.strip():
                    print(f"    {line.strip()}")
        if not success:
            all_ok = False

    return all_ok, total_time

def _gen_node_script(cfg, tasks, node):
    """
    生成节点下载脚本(Python)。
    脚本在Docker容器verl的ms环境内运行,不需要pip install或环境设置。
    使用 huggingface_hub.snapshot_download 下载分配的文件,支持断点续传和无限重试。
    """
    download_cfg = cfg["download"]
    out_base = cfg["output"]["base_dir"]
    max_workers = download_cfg.get("max_workers", 8)
    max_retries = download_cfg.get("max_retries", 999)
    retry_delay = download_cfg.get("retry_delay", 5)
    resume = download_cfg.get("resume", True)
    token = download_cfg.get("token", "")

    # 构建任务JSON
    tasks_json = []
    for t in tasks:
        ds_name = t["ds_name"]
        ds_cfg = cfg["datasets"][ds_name]
        ds_out = cfg["output"]["subdir"].get(ds_name, ds_name)
        local_dir = os.path.join(out_base, ds_out)

        file_paths = [f["path"] for f in t["files"]]

        tasks_json.append({
            "ds_name": ds_name,
            "repo_id": ds_cfg["repo_id"],
            "repo_type": ds_cfg.get("repo_type", "dataset"),
            "revision": ds_cfg.get("revision", "main"),
            "allow": file_paths,
            "_file_list": file_paths,
            "local_dir": local_dir,
        })

    # 生成脚本: 使用 __PLACEHOLDER__ 替换避免 f-string 花括号问题
    # 脚本不需要设置环境变量(由docker exec的_DOCKER_ENV负责)
    script = '''#!/usr/bin/env python3
"""自动生成的下载脚本 - 节点: __NODE_ALIAS__ (__NODE_HOST__)
在Docker容器verl的ms环境内运行,环境变量由docker exec设置。"""
import os
import sys
import time

from huggingface_hub import snapshot_download

# --- 下载配置 ---
MAX_RETRIES = __MAX_RETRIES__
DELAY_SECONDS = __RETRY_DELAY__
MAX_WORKERS = __MAX_WORKERS__
TOKEN = "__TOKEN__"
RESUME = __RESUME__

# --- 任务列表 ---
TASKS = __TASKS_JSON__

def download_task(ds_name, repo_id, repo_type, revision, patterns, local_dir):
    """下载单个数据集的任务。"""
    os.makedirs(local_dir, exist_ok=True)

    # 检查是否全部已完成(如果开启resume)
    if RESUME:
        all_exist = True
        for fpath in patterns.get("_file_list", []):
            dest = os.path.join(local_dir, fpath)
            if not os.path.exists(dest):
                all_exist = False
                break
        if all_exist and patterns.get("_file_list"):
            print(f"  [{ds_name}] 所有文件已存在,跳过")
            return True

    retry_count = 0
    while retry_count < MAX_RETRIES:
        try:
            print(f"  [{ds_name}] 尝试 {retry_count + 1}/{MAX_RETRIES}: {repo_id}")
            kwargs = dict(
                repo_id=repo_id,
                repo_type=repo_type,
                local_dir=local_dir,
                max_workers=MAX_WORKERS,
            )
            if revision:
                kwargs["revision"] = revision
            if TOKEN:
                kwargs["token"] = TOKEN
            allow = patterns.get("allow", [])
            if allow:
                kwargs["allow_patterns"] = allow
            if RESUME:
                kwargs["resume_download"] = True

            snapshot_download(**kwargs)
            print(f"  [{ds_name}] 完成!")
            return True

        except Exception as e:
            retry_count += 1
            print(f"  [{ds_name}] 失败 ({retry_count}/{MAX_RETRIES}): {e}")
            if retry_count < MAX_RETRIES:
                print(f"  等待 {DELAY_SECONDS} 秒后重试...")
                time.sleep(DELAY_SECONDS)

    print(f"  [{ds_name}] 已达最大重试次数,放弃")
    return False

def main():
    print(f"节点: __NODE_ALIAS__ (__NODE_HOST__)")
    print(f"任务数: {len(TASKS)}")
    print(f"输出目录: __OUT_BASE__")
    print()

    all_ok = True
    for task in TASKS:
        print(f"--- {task['ds_name']} ---")
        ok = download_task(
            ds_name=task["ds_name"],
            repo_id=task["repo_id"],
            repo_type=task["repo_type"],
            revision=task["revision"],
            patterns=task,
            local_dir=task["local_dir"],
        )
        if not ok:
            all_ok = False

    if all_ok:
        print("\\nNODE_DONE: 所有任务成功完成")
        sys.exit(0)
    else:
        print("\\nNODE_DONE: 部分任务失败")
        sys.exit(1)

if __name__ == "__main__":
    main()
'''

    # 替换占位符
    script = script.replace("__NODE_ALIAS__", node["alias"])
    script = script.replace("__NODE_HOST__", node["host"])
    script = script.replace("__MAX_RETRIES__", str(max_retries))
    script = script.replace("__RETRY_DELAY__", str(retry_delay))
    script = script.replace("__MAX_WORKERS__", str(max_workers))
    script = script.replace("__TOKEN__", token)
    script = script.replace("__RESUME__", "True" if resume else "False")
    script = script.replace("__OUT_BASE__", out_base)
    script = script.replace("__TASKS_JSON__", json.dumps(tasks_json, ensure_ascii=False, indent=2))

    return script

# ============================================================================
# 验证
# ============================================================================

def verify_downloads(cfg, scan_results, selected_nodes):
    """验证下载结果: 检查每个数据集的文件是否都存在。"""
    out_base = cfg["output"]["base_dir"]

    print(f"\n{'='*60}")
    print("下载验证")
    print(f"{'='*60}")

    all_ok = True
    total_verified = 0
    total_missing = 0
    total_size_verified = 0

    for ds_name, result in scan_results.items():
        ds_out = cfg["output"]["subdir"].get(ds_name, ds_name)
        local_dir = os.path.join(out_base, ds_out)
        files = result["files"]

        existing = 0
        missing = 0
        size_verified = 0

        for f in files:
            fpath = os.path.join(local_dir, f["path"])
            if os.path.exists(fpath):
                existing += 1
                size_verified += f["size"]
            else:
                missing += 1
                total_missing += 1

        total_verified += existing
        total_size_verified += size_verified

        status = "✓" if missing == 0 else f"⚠ {missing}个文件缺失"
        print(f"  {ds_name}: {existing}/{len(files)} 文件存在, {_format_size(size_verified)} {status}")

        if missing > 0:
            all_ok = False
            # 列出部分缺失文件
            missing_files = [f["path"] for f in files if not os.path.exists(os.path.join(local_dir, f["path"]))]
            for mf in missing_files[:5]:
                print(f"    缺失: {mf}")
            if len(missing_files) > 5:
                print(f"    ... 还有 {len(missing_files) - 5} 个文件缺失")

    print(f"\n  总计: {total_verified} 文件已下载, {_format_size(total_size_verified)}")

    # 写入manifest
    manifest = {
        "name": "数据下载清单",
        "created_at": datetime.now().isoformat(),
        "output_base": out_base,
        "nodes": [{"alias": n["alias"], "host": n["host"]} for n in selected_nodes],
        "datasets": {},
    }

    for ds_name, result in scan_results.items():
        ds_out = cfg["output"]["subdir"].get(ds_name, ds_name)
        local_dir = os.path.join(out_base, ds_out)
        existing = sum(1 for f in result["files"] if os.path.exists(os.path.join(local_dir, f["path"])))
        manifest["datasets"][ds_name] = {
            "repo_id": result["repo_id"],
            "output_dir": local_dir,
            "total_files": result["total_files"],
            "downloaded_files": existing,
            "total_size": result["total_size"],
            "status": "complete" if existing == result["total_files"] else "incomplete",
        }

    manifest_path = os.path.join(out_base, "download_manifest.json")
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
    print(f"  清单已写入: {manifest_path}")

    if all_ok:
        print(f"\n  ✓ 所有文件验证通过!")
    else:
        print(f"\n  ⚠ 有 {total_missing} 个文件缺失,可使用 --resume 重新下载")

    return all_ok

# ============================================================================
# 扫描结果持久化
# ============================================================================

def _save_scan_results(cfg, scan_results):
    """保存扫描结果到JSON,供--skip-scan使用。"""
    out_base = cfg["output"]["base_dir"]
    os.makedirs(out_base, exist_ok=True)
    path = os.path.join(out_base, f"scan_result_{cfg['_config_name']}.json")
    with open(path, "w") as f:
        json.dump(scan_results, f, indent=2, ensure_ascii=False)
    print(f"扫描结果已保存: {path}")

def _load_scan_results(cfg):
    """加载之前的扫描结果。"""
    out_base = cfg["output"]["base_dir"]
    path = os.path.join(out_base, f"scan_result_{cfg['_config_name']}.json")
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    return None

# ============================================================================
# 主流程
# ============================================================================

def main():
    parser = argparse.ArgumentParser(
        description="数据集下载框架 — 多节点并行下载HuggingFace数据集",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python run.py configs/ultra_fineweb.yaml              # 完整流程
  python run.py configs/ultra_fineweb.yaml --scan-only  # 仅扫描
  python run.py configs/ultra_fineweb.yaml --resume      # 断点续传
  python run.py configs/ultra_fineweb.yaml --nodes 0,2   # 指定节点
        """
    )
    parser.add_argument("config", help="YAML配置文件路径")
    parser.add_argument("--scan-only", action="store_true", help="仅扫描数据集结构,不下载")
    parser.add_argument("--skip-scan", action="store_true", help="跳过扫描,使用上次扫描结果直接下载")
    parser.add_argument("--resume", action="store_true", help="增量续传(跳过已下载文件)")
    parser.add_argument("--nodes", type=str, default=None, help="指定节点编号(逗号分隔,如 0,2,4)")
    args = parser.parse_args()

    cfg = load_config(args.config)

    print(f"{'='*60}")
    print(f"数据下载: {args.config}")
    print(f"{'='*60}")

    # 解析节点编号
    node_indices = None
    if args.nodes:
        try:
            node_indices = [int(x.strip()) for x in args.nodes.split(",")]
        except ValueError:
            print(f"[ERROR] --nodes 参数无效: {args.nodes}")
            sys.exit(1)

    # ---- 1. 扫描 ----
    if args.skip_scan or args.resume:
        # 尝试加载之前的扫描结果
        scan_results = _load_scan_results(cfg)
        if scan_results:
            print(f"使用已有扫描结果")
            _print_scan_summary(scan_results)
        else:
            print("未找到扫描结果,重新扫描...")
            scan_results = {}
            for ds_name, ds_cfg in cfg["datasets"].items():
                scan_results[ds_name] = scan_dataset(ds_name, ds_cfg, cfg["download"])
            _save_scan_results(cfg, scan_results)
            _print_scan_summary(scan_results)
    else:
        scan_results = {}
        for ds_name, ds_cfg in cfg["datasets"].items():
            scan_results[ds_name] = scan_dataset(ds_name, ds_cfg, cfg["download"])
        _save_scan_results(cfg, scan_results)
        _print_scan_summary(scan_results)

    if args.scan_only:
        print("\n--scan-only 模式: 仅扫描完成,不下载。")
        return

    # ---- 2. 选择节点 ----
    selected_nodes = _select_nodes(cfg, node_indices)

    # ---- 2b. 节点前置条件检查 ----
    print(f"\n{'='*60}")
    print("节点前置条件检查")
    print(f"{'='*60}")
    rt = cfg["runtime"]
    out_base = cfg["output"]["base_dir"]
    all_nodes_ok = True
    for node in selected_nodes:
        ok, checks = check_node_prerequisites(node, rt, out_base)
        mark = "✓" if ok else "✗"
        print(f"\n  {mark} {node['alias']} ({node['host']}):")
        for check_name, check_ok, detail in checks:
            m = "✓" if check_ok else "✗"
            print(f"      {m} {check_name}: {detail}")
        if not ok:
            all_nodes_ok = False

    if not all_nodes_ok:
        print(f"\n  ⚠ 部分节点前置条件不满足,请修复后重试。")
        sys.exit(1)
    print(f"\n  所有节点前置条件满足。")

    # ---- 3. 分配任务 ----
    node_tasks = _split_tasks(scan_results, selected_nodes, cfg)

    # ---- 4. 显示方案并确认 ----
    _print_download_plan(cfg, node_tasks, selected_nodes)

    # ---- 5. 启动下载 ----
    print(f"\n{'='*60}")
    print("启动下载")
    print(f"{'='*60}")
    all_ok, total_time = launch_downloads(cfg, node_tasks, selected_nodes)

    # ---- 6. 验证 ----
    print(f"\n{'='*60}")
    print("验证")
    print(f"{'='*60}")
    verify_downloads(cfg, scan_results, selected_nodes)

if __name__ == "__main__":
    main()
