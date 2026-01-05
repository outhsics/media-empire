
import asyncio
import os
import sys
import httpx
from pathlib import Path

# Add project root to python path
sys.path.insert(0, os.getcwd())

from backend.core.config import load_env

def main():
    print("=== Aliyun Wanx Verification ===")
    
    # Load env
    load_env()
    api_key = os.environ.get("DASHSCOPE_API_KEY")
    
    if not api_key:
        print("[!] Error: DASHSCOPE_API_KEY not found in environment variables.")
        return

    print(f"[*] API Key found: {api_key[:6]}******")
    
    import logging
    logging.basicConfig(level=logging.INFO)
    
    try:
        from dashscope import VideoSynthesis
        print("[*] Successfully imported VideoSynthesis")
        print("Attributes of VideoSynthesis:", dir(VideoSynthesis))
        # Check if Models exists inside VideoSynthesis
        if hasattr(VideoSynthesis, 'Models'):
             # print("VideoSynthesis.Models:", dir(VideoSynthesis.Models))
             print(f"Value of wanx_2_1_i2v_plus: {VideoSynthesis.Models.wanx_2_1_i2v_plus}")
    except ImportError as e:
        print(f"[!] Critical: Failed to import VideoSynthesis: {e}")
        return

    # Check Article Access
    print("[*] Checking Article Accessibility...")
    # outputs/2026-01-04/星辰变_大战_斗罗大陆/article/article.md
    test_url = "http://localhost:8000/assets/2026-01-04/星辰变_大战_斗罗大陆/article/article.md"
    try:
        r = httpx.get(test_url)
        if r.status_code == 200:
            print(f"[+] Article is accessible: {test_url}")
        else:
            print(f"[-] Article access failed: {r.status_code} at {test_url}")
    except Exception as e:
        print(f"[!] Failed to connect to API: {e}")

    # Create dummy image
    img_path = Path("aliyun_test_input.png")
    if not img_path.exists():
        from PIL import Image, ImageDraw
        img = Image.new('RGB', (1024, 1024), color='blue')
        d = ImageDraw.Draw(img)
        d.text((10,10), "Aliyun Test", fill='white')
        img.save(img_path)

    from backend.modules.video_cloud import video_cloud_client
    
    print("[*] Submitting task to Aliyun...")
    
    async def run_gen():
        result = await video_cloud_client.generate_i2v(
            image_path=str(img_path.absolute()),
            prompt="Simple camera movement, high quality",
            output_path="aliyun_test_output.mp4"
        )
        return result

    try:
        result = asyncio.run(run_gen())
        if result:
            print(f"[+] Success! Video generated at: {result}")
        else:
            print("[-] Generation failed. Check logs for details.")
    except Exception as e:
        print(f"[!] Exception during generation: {e}")

if __name__ == "__main__":
    main()
