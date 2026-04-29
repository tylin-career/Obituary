import requests
import json
from pathlib import Path
import logging

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)

BASE_URL = "http://127.0.0.1:5001"

def test_api_flow():
    """
    Test the full API flow mimicking the UI buttons:
    1. Upload image (/api/upload)
    2. OCR extract (/api/ocr)
    3. Preview obituary (/api/preview)
    """
    logger.info("Starting API End-to-End Test")
    
    # Check if server is running
    try:
        requests.get(BASE_URL)
    except requests.exceptions.ConnectionError:
        logger.error(f"Flask server is not running on {BASE_URL}. Please start it first.")
        return

    # 1 & 2. Test Upload and OCR API (Combined in /api/ocr)
    logger.info("Testing POST /api/ocr ...")
    test_image_path = Path("input/1_input.jpg")
    if not test_image_path.exists():
        logger.error(f"Test image not found at {test_image_path}")
        return

    with open(test_image_path, "rb") as f:
        files = {"image": f}
        resp = requests.post(f"{BASE_URL}/api/ocr", files=files)
        
    if resp.status_code != 200:
        logger.error(f"OCR API failed: {resp.text}")
        return
        
    ocr_data = resp.json()
    logger.info("OCR API success. Extracted Data keys: %s", list(ocr_data.keys()))

    # Prepare dummy data for preview based on OCR structure
    # In a real scenario, this is the edited form data submitted by the user
    request_payload = {
        "deceased": {
            "name": "林大明",
            "gender": "男",
            "age": 88,
            "religion": "一般信仰",
            "birth_date": {"roc_year": 27, "month": 5, "day": 12},
            "death_date": {"roc_year": 115, "month": 1, "day": 10, "hour": 14, "minute": 30}
        },
        "ceremony": {
            "date": {"roc_year": 115, "month": 1, "day": 25},
            "weekday": "六",
            "venue_name": "懷愛館",
            "venue_hall": "景行一廳",
            "venue_floor": "景行樓一樓",
            "venue_address": "台北市大安區辛亥路三段",
            "family_time": "上午八時",
            "public_time": "上午九時",
            "after_action": "發引火化"
        },
        "family_members": [
            {"role": "護喪妻", "name": "王小美"},
            {"role": "孝男", "name": "林志成"}
        ],
        "title_style": "intimate",
        "template_id": "mountain_green"
    }

    # 3. Test Preview API
    logger.info("Testing POST /api/preview ...")
    resp = requests.post(f"{BASE_URL}/api/preview", json=request_payload)
    
    if resp.status_code != 200:
        logger.error(f"Preview API failed (Status {resp.status_code}): {resp.text}")
        return
        
    preview_bytes = resp.content
    preview_path = Path("generated/test_api_preview.jpg")
    preview_path.parent.mkdir(exist_ok=True)
    with open(preview_path, "wb") as f:
        f.write(preview_bytes)
        
    logger.info(f"Preview API success. Preview image saved to {preview_path} ({len(preview_bytes)} bytes)")
    logger.info("All functional button APIs tested successfully!")

if __name__ == "__main__":
    test_api_flow()
