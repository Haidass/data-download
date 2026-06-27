import os
import time
from huggingface_hub import snapshot_download

# --- 配置区 ---
REPO_ID = "BAAI/CCI4.0-M2-Base-v1"
REPO_TYPE = "dataset"
# 只下载 data/ultrafineweb_zh 子目录
ALLOW_PATTERNS = ["zh_cc-high-loss0/*","zh_cc-high-loss1/*", "zh_cc-high-loss2/*"]
LOCAL_DIR = "/mnt/models/DATA_INIT/CCI4_zh_cc"  # 下载指定目录
MAX_RETRIES = 999       # 近乎无限次重试
DELAY_SECONDS = 5       # 每次崩溃后等待 5 秒再重试

os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
# 开启高速下载插件（需先 pip install hf_transfer）
os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1"
HF_TOKEN = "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"
def download_with_retry():
    retry_count = 0
    while retry_count < MAX_RETRIES:
        try:
            print(f"\n[开始/恢复下载] 尝试次数: {retry_count + 1}")
            print(f"仅下载目录: {ALLOW_PATTERNS}")

            snapshot_download(
                repo_id=REPO_ID,
                repo_type=REPO_TYPE,
                local_dir=LOCAL_DIR,
                local_dir_use_symlinks=False,   # 直接下载物理文件
                resume_download=True,            # 核心：开启断点续传
                max_workers=8,                   # 并发线程数
                allow_patterns=ALLOW_PATTERNS,   # 只下载指定子目录
                token=HF_TOKEN
            )

            print("\n✅ 下载成功完成！")
            break  # 成功后退出循环

        except Exception as e:
            retry_count += 1
            print(f"\n❌ 检测到网络问题或中断: {e}")
            print(f"等待 {DELAY_SECONDS} 秒后自动重试...")
            time.sleep(DELAY_SECONDS)

if __name__ == "__main__":
    # 确保安装了必要库: pip install huggingface_hub hf_transfer
    download_with_retry()
