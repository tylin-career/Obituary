import os
import logging
from pathlib import Path

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)

import config
from models import ObituaryRequest, DeceasedInfo, CeremonyInfo, FamilyMember, DateInfo
from generator.ai_text_generator import generate_text_ai
from renderer.gemini_renderer import generate_obituary_image

def run_test():
    # 1. Create a sample request
    req = ObituaryRequest(
        deceased=DeceasedInfo(
            name="林大明",
            gender="男",
            age=88,
            religion="一般信仰",
            birth_date=DateInfo(roc_year=27, month=5, day=12),
            death_date=DateInfo(roc_year=115, month=1, day=10, hour=14, minute=30)
        ),
        ceremony=CeremonyInfo(
            date=DateInfo(roc_year=115, month=1, day=25),
            weekday="六",
            venue_name="懷愛館",
            venue_hall="景行一廳",
            venue_floor="景行樓一樓",
            venue_address="台北市大安區辛亥路三段三三○號",
            family_time="上午八時",
            public_time="上午九時",
            after_action="發引火化"
        ),
        family_members=[
            FamilyMember(role="護喪妻", name="王小美"),
            FamilyMember(role="孝男", name="林志成")
        ],
        title_style="intimate",
        template_id="mountain_green"
    )

    logger.info("--- Step 1: AI Text Generation ---")
    try:
        text_data = generate_text_ai(req)
        logger.info("Text generation success.")
    except Exception as e:
        logger.error("Text generation failed: %s", e)
        return

    logger.info("--- Step 2: Gemini Image Generation ---")
    try:
        image_bytes = generate_obituary_image(text_data)
        
        # Save image
        out_path = Path("generated/test_gemini_pipeline.jpg")
        out_path.parent.mkdir(exist_ok=True)
        out_path.write_bytes(image_bytes)
        logger.info("Screenshot success. Saved to %s (%d bytes)", out_path, len(image_bytes))
    except Exception as e:
        logger.error("Image generation failed: %s", e, exc_info=True)
        return

    logger.info("--- SUCCESS! Test completed. ---")

if __name__ == "__main__":
    run_test()
