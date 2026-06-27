import os
import time
from huggingface_hub import snapshot_download

# --- 配置区 ---
REPO_ID = "bigcode/starcoderdata"
REPO_TYPE = "dataset"
LOCAL_DIR = "/mnt/data/zc/starcoderdata"  # 你的下载路径
# 填写你的有效 Token
HF_TOKEN = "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"

# 指定你想下载的编程语言目录（示例：Python 和 Java）
# 如果想下载全部，请改为 ["**"]
    

MAX_RETRIES = 999  
DELAY_SECONDS = 10  # 鉴于 API 限制，重试等待时间稍微长一点更稳

# 镜像站与加速配置
os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "0" 

def download_starcoder():
    retry_count = 0
    while retry_count < MAX_RETRIES:
        try:
            print(f"\n[开始/恢复下载] 尝试次数: {retry_count + 1}")
            
            # 使用 snapshot_download，并显式传入 token
            snapshot_download(
                repo_id=REPO_ID,
                repo_type=REPO_TYPE,
                local_dir=LOCAL_DIR,
                token=HF_TOKEN,                # 核心：验证身份
                local_dir_use_symlinks=False, 
                resume_download=True,          
                max_workers=4,                 # 并发数
                # 如果遇到某些大文件校验极慢，可以尝试关闭 tqdm 进度条提升稳定性
                # tqdm_class=None 
            )
            
            print("\n✅ StarCoder 数据集指定部分下载成功！")
            break  
            
        except Exception as e:
            retry_count += 1
            print(f"\n❌ 任务中断 (可能由于 Token 验证或网络问题): {e}")
            # 如果报错包含 "401 Client Error"，说明 Token 可能失效或无权访问该库
            if "401" in str(e):
                print("🚨 提示：请检查 Token 是否正确，或者是否在 HuggingFace 页面上同意了该数据集的使用协议。")
            
            print(f"等待 {DELAY_SECONDS} 秒后自动重试...")
            time.sleep(DELAY_SECONDS)

if __name__ == "__main__":
    # 执行前确保环境已就绪
    # pip install -i https://pypi.tuna.tsinghua.edu.cn/simple -U huggingface_hub hf_transfer
    download_starcoder()
