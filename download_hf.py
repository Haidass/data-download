import os
import time
import argparse
from huggingface_hub import snapshot_download

# 环境变量全局配置
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
# 开启高速下载插件（需先 pip install hf_transfer）
os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1"

def download_with_retry(repo_id, repo_type, allow_patterns, local_dir, max_retries, delay_seconds):
    retry_count = 0
    while retry_count < max_retries:
        try:
            print(f"\n[开始/恢复下载] 尝试次数: {retry_count + 1}")
            print(f"仓库ID: {repo_id}")
            print(f"仅下载匹配文件: {allow_patterns}")
            print(f"本地保存路径: {local_dir}")

            snapshot_download(
                repo_id=repo_id,
                repo_type=repo_type,
                local_dir=local_dir,
                local_dir_use_symlinks=False,   # 直接下载物理文件
                resume_download=True,            # 核心：开启断点续传
                max_workers=8,                   # 并发线程数
                # allow_patterns=allow_patterns,   # 只下载指定子目录
            )

            print("\n✅ 下载成功完成！")
            break  # 成功后退出循环

        except Exception as e:
            retry_count += 1
            print(f"\n❌ 检测到网络问题或中断: {e}")
            print(f"等待 {delay_seconds} 秒后自动重试...")
            time.sleep(delay_seconds)

if __name__ == "__main__":
    # 命令行参数解析
    parser = argparse.ArgumentParser(description="HuggingFace 数据集断点续传下载工具")
    parser.add_argument("--repo-id", type=str, required=True, help="仓库ID，如 openbmb/Ultra-FineWeb-L3")
    parser.add_argument("--repo-type", type=str, default="dataset", help="仓库类型 dataset/model")
    parser.add_argument("--allow-patterns", type=str, nargs="+", required=False, default=[], help="过滤下载目录，如 data/ultrafineweb_zh_l3/*")
    parser.add_argument("--local-dir", type=str, required=True, help="本地存储根目录")
    parser.add_argument("--max-retries", type=int, default=999, help="最大重试次数")
    parser.add_argument("--delay-seconds", type=int, default=5, help="失败重试间隔秒数")

    args = parser.parse_args()

    # 确保安装依赖: pip install huggingface_hub hf_transfer
    download_with_retry(
        repo_id=args.repo_id,
        repo_type=args.repo_type,
        allow_patterns=args.allow_patterns,
        local_dir=args.local_dir,
        max_retries=args.max_retries,
        delay_seconds=args.delay_seconds
    )