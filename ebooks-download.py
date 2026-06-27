import os
import time
from huggingface_hub import snapshot_download

# --- 配置区 ---
REPO_ID = "HaidassDatas/e-books"
REPO_TYPE = "dataset"
LOCAL_DIR = "/mnt/models/DATA_INIT/e-books"  # 下载指定目录
MAX_RETRIES = 999  # 近乎无限次重试
DELAY_SECONDS = 5     # 每次崩溃后等待 5 秒再重试

# ⚠️ 请确保这里换成你真正的 HF Token（两边都是英文半角双引号）
HF_TOKEN = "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" 

# --- 环境设置 ---
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
os.environ["HF_TOKEN"] = HF_TOKEN

# ⚠️ 强烈建议关闭 hf_transfer，因为它在国内镜像站环境下极易导致连接彻底挂掉
if "HF_HUB_ENABLE_HF_TRANSFER" in os.environ:
    del os.environ["HF_HUB_ENABLE_HF_TRANSFER"]

def download_with_retry():
    retry_count = 0
    while retry_count < MAX_RETRIES:
        try:
            print(f"\n[开始/恢复下载] 尝试次数: {retry_count + 1}")
            
            snapshot_download(
                repo_id=REPO_ID,
                repo_type=REPO_TYPE,
                local_dir=LOCAL_DIR,
                local_dir_use_symlinks=False,  # 直接下载物理文件
                token=HF_TOKEN,
                max_workers=8                  # 镜像站多线程推荐 4-8，太大容易被镜像站限流封 IP
            )
            
            print("\n✅ 下载成功完成！")
            break  # 成功后退出循环
            
        except Exception as e:
            retry_count += 1
            print(f"\n❌ 检测到网络问题或中断: {e}")
            print(f"等待 {DELAY_SECONDS} 秒后自动重试...")
            time.sleep(DELAY_SECONDS)

if __name__ == "__main__":
    download_with_retry()