import os
import time
from huggingface_hub import hf_hub_download
from concurrent.futures import ThreadPoolExecutor

# --- 配置区 ---
REPO_ID = "m-a-p/MAP-CC"
#LOCAL_DIR = "/mnt/data/zc/MAP-CC"
LOCAL_DIR = "/mnt/nfs_03_data/MAP-CC"

HF_TOKEN = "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" 

# 1. 自动从当前目录读取所有指针文件的文件名
# 排除掉隐藏文件和文件夹
FILE_LIST = [f for f in os.listdir(LOCAL_DIR) if os.path.isfile(os.path.join(LOCAL_DIR, f)) and not f.startswith('.')]

# 环境变量
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1" 

def download_single_file(filename):
    if filename in ["README.md", "LICENSE", "data-ratio.png"]: # 排除掉非 LFS 文件
        return

    success = False
    retry_count = 0
    while not success and retry_count < 10:
        try:
            hf_hub_download(
                repo_id=REPO_ID,
                filename=filename,
                repo_type="dataset",
                local_dir=LOCAL_DIR,
                token=HF_TOKEN,               # 必须加 Token
                local_dir_use_symlinks=False,
                resume_download=True
            )
            print(f"✅ 成功: {filename}")
            success = True
        except Exception as e:
            retry_count += 1
            print(f"❌ 失败重试 ({retry_count}/10) {filename}: {e}")
            time.sleep(5)

def main():
    print(f"检测到待下载文件数: {len(FILE_LIST)}")
    # 建议先用 4 线程，稳住后再调高
    with ThreadPoolExecutor(max_workers=4) as executor:
        executor.map(download_single_file, FILE_LIST)

if __name__ == "__main__":
    main()
