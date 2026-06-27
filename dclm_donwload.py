import os
import time
import requests
from huggingface_hub import hf_hub_download
from concurrent.futures import ThreadPoolExecutor

# --- 配置区 ---
REPO_ID = "mlfoundations/dclm-baseline-1.0-parquet"
LOCAL_DIR = "/mnt/models/DATA_INIT/dclm"
ENDPOINT = "https://hf-mirror.com"

os.environ["HF_ENDPOINT"] = ENDPOINT
os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1"


def list_dir(repo_id, path, endpoint, page_size=1000):
    """获取某个目录下所有条目，自动翻页"""
    base_url = f"{endpoint}/api/datasets/{repo_id}/tree/main"
    items = []
    page = 1
    while True:
        url = f"{base_url}/{path}?p={page}&page_size={page_size}"
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        data = r.json()
        if not data:
            break
        items.extend(data)
        if len(data) < page_size:
            break
        page += 1
        time.sleep(0.2)
    return items


def get_file_list(repo_id, endpoint, root="filtered"):
    """递归展开所有目录，收集全部 parquet 文件"""
    print(f"🔍 开始递归扫描目录: {root}")
    all_files = []

    def recurse(path):
        entries = list_dir(repo_id, path, endpoint)
        for item in entries:
            if item['type'] == 'file' and item['path'].endswith('.parquet'):
                all_files.append(item['path'])
                if len(all_files) % 500 == 0:
                    print(f"  📄 已发现 {len(all_files)} 个文件...")
            elif item['type'] == 'directory':
                recurse(item['path'])  # 递归进入子目录

    recurse(root)
    all_files.sort()
    print(f"✅ 共获取到 {len(all_files)} 个 parquet 文件")
    return all_files


def download_file(filename):
    dest = os.path.join(LOCAL_DIR, filename)
    if os.path.exists(dest):
        return

    for retry in range(10):
        try:
            hf_hub_download(
                repo_id=REPO_ID,
                filename=filename,
                repo_type="dataset",
                local_dir=LOCAL_DIR,
                local_dir_use_symlinks=False,
                resume_download=True,
                endpoint=ENDPOINT,
            )
            print(f"✅ 成功: {filename}")
            return
        except Exception as e:
            print(f"❌ 失败重试 ({retry+1}/10) {filename}: {e}")
            time.sleep(2)

    print(f"⛔ 放弃: {filename}，已重试10次")


def main():
    target_files = get_file_list(REPO_ID, ENDPOINT, root="filtered")

    if not target_files:
        print("未发现匹配的 parquet 文件，退出。")
        return

    os.makedirs(LOCAL_DIR, exist_ok=True)
    print(f"\n🚀 开始并行下载 (8 线程)，共 {len(target_files)} 个文件...")

    with ThreadPoolExecutor(max_workers=8) as executor:
        executor.map(download_file, target_files)

    print("🎉 全部下载完成！")


if __name__ == "__main__":
    main()
