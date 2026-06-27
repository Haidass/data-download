import os
import time
from huggingface_hub import hf_hub_download
from concurrent.futures import ThreadPoolExecutor

# --- 配置区 ---
REPO_ID = "allenai/c4"
# 指定为当前目录 "."，它会自动创建 en/ 文件夹并保持结构
LOCAL_DIR = "/mnt/data/zc/c4"  

# 严格匹配仓库内的文件路径
FILE_LIST = (
    [f"en/c4-train.{i:05d}-of-01024.json.gz" for i in range(1024)] +
    [f"en/c4-validation.{i:05d}-of-00008.json.gz" for i in range(8)]
)

# 环境变量：国内镜像 + 高速插件
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1" 

def download_single_file(filename):
    success = False
    retry_count = 0
    while not success and retry_count < 10:
        try:
            hf_hub_download(
                repo_id=REPO_ID,
                filename=filename,
                repo_type="dataset",
                local_dir=LOCAL_DIR,
                local_dir_use_symlinks=False, # 必须为 False，确保下到的是原始文件
                resume_download=True
            )
            print(f"✅ 成功: {filename}")
            success = True
        except Exception as e:
            retry_count += 1
            print(f"❌ 失败重试 ({retry_count}/10) {filename}: {e}")
            time.sleep(2)

def main():
    # 使用 8 线程并发，暴力点名下载
    with ThreadPoolExecutor(max_workers=8) as executor:
        executor.map(download_single_file, FILE_LIST)

if __name__ == "__main__":
    main()
