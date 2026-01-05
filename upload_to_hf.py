
import asyncio
import os
import sys
from pathlib import Path
from tqdm import tqdm

# Add project root to python path
sys.path.insert(0, os.getcwd())

from backend.core.config import load_env, STORAGE
from backend.core.storage import storage_service
from backend.core.logger import logger

async def upload_all():
    """上传所有 output 文件到 Hugging Face"""
    load_env()
    
    # 重新加载配置以获取最新环境变量
    STORAGE.hf_token = os.environ.get("HF_TOKEN", "")
    STORAGE.hf_repo_id = os.environ.get("HF_REPO_ID", "media-empire-assets")
    
    if not STORAGE.is_configured:
        print("[!] Error: HF_TOKEN 或 HF_REPO_ID 未配置。")
        print("请在 .env 文件中添加或临时设置环境变量。")
        return

    print(f"[*] 初始化存储服务 (仓库: {STORAGE.hf_repo_id})...")
    storage_service.initialize()
    if not storage_service._initialized:
        print("[!] 存储服务初始化失败，请检查 Token 和网络。")
        return

    output_dir = Path("outputs")
    if not output_dir.exists():
        print("[!] outputs 目录不存在。")
        return

    # 收集所有文件
    files_to_upload = []
    print("[*] 扫描本地文件...")
    for file_path in output_dir.rglob("*"):
        if file_path.is_file() and not file_path.name.startswith("."):
            files_to_upload.append(file_path)

    print(f"[*] 发现 {len(files_to_upload)} 个文件。开始上传...")
    
    success_count = 0
    fail_count = 0
    
    # 并发上传信号量
    sem = asyncio.Semaphore(5)
    
    async def _upload_worker(fp: Path):
        nonlocal success_count, fail_count
        async with sem:
            try:
                rel_path = fp.relative_to(output_dir)
                # 使用 outputs/ 前缀保持结构，或者直接 task 结构
                # 这里为了简单，保持 outputs 目录下的相对路径
                # 例如: outputs/date/slug/file -> date/slug/file
                object_name = str(rel_path)
                
                url = await storage_service.upload_file(fp, object_name)
                if url:
                    # tqdm.write(f"[+] Uploaded: {object_name}")
                    return True
                else:
                    tqdm.write(f"[-] Failed: {object_name}")
                    return False
            except Exception as e:
                tqdm.write(f"[!] Error {fp}: {e}")
                return False

    # 创建进度条
    tasks = [_upload_worker(fp) for fp in files_to_upload]
    
    # 使用 tqdm 显示进度
    for f in tqdm(asyncio.as_completed(tasks), total=len(tasks), unit="file"):
        result = await f
        if result:
            success_count += 1
        else:
            fail_count += 1

    print("\n=== 上传完成 ===")
    print(f"成功: {success_count}")
    print(f"失败: {fail_count}")
    if success_count > 0:
        print(f"示例 URL: https://huggingface.co/datasets/{STORAGE.hf_repo_id}/resolve/main/{files_to_upload[0].relative_to(output_dir)}")

def main():
    try:
        asyncio.run(upload_all())
    except KeyboardInterrupt:
        print("\n[!] 用户中断")

if __name__ == "__main__":
    main()
