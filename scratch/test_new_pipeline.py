"""
End-to-End Test for the new AI Rendering Pipeline
Test: data -> Text AI -> HTML AI -> Screenshot
"""
import os
import json
import logging
from pathlib import Path

# Setup logging
logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')
logger = logging.getLogger(__name__)

# Mock settings/env if needed
# os.environ["OPENAI_API_KEY"] = "..." (loaded from .env by config)

import config
from models import ObituaryRequest, DeceasedInfo, CeremonyInfo, FamilyMember, DateInfo
from generator.ai_text_generator import generate_text_ai
from renderer.ai_html_generator import generate_html
from renderer.html_renderer import screenshot_html_to_bytes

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
            FamilyMember(role="孝男", name="林志成"),
            FamilyMember(role="孝媳", name="周若男"),
            FamilyMember(role="孝孫", name="林冠宇"),
            FamilyMember(role="孝孫女", name="林心怡")
        ],
        title_style="intimate",
        template_id="mountain_green",
        decline_gifts=True,
        show_qrcode=False
    )

    logger.info("--- Step 1: AI Text Generation ---")
    try:
        text_data = generate_text_ai(req)
        logger.info("Text generation success. Body segments: %d", len(text_data['body_paragraphs']))
    except Exception as e:
        logger.error("Text generation failed: %s", e)
        return

    logger.info("--- Step 2: AI HTML Generation ---")
    try:
        html_content = generate_html(text_data)
        # Save HTML for inspection
        html_out = Path("generated/test_new_pipeline.html")
        html_out.parent.mkdir(exist_ok=True)
        html_out.write_text(html_content, encoding="utf-8")
        logger.info("HTML generation success. Saved to %s", html_out)
    except Exception as e:
        logger.error("HTML generation failed: %s", e)
        return

    logger.info("--- Step 3: Playwright Screenshot ---")
    try:
        jpg_bytes = screenshot_html_to_bytes(html_content, preview=False)
        jpg_out = Path("generated/test_new_pipeline.jpg")
        jpg_out.write_bytes(jpg_bytes)
        logger.info("Screenshot success. Saved to %s (%d bytes)", jpg_out, len(jpg_bytes))
    except Exception as e:
        logger.error("Screenshot failed: %s", e, exc_info=True)
        return

    logger.info("--- SUCCESS! Test completed. ---")

if __name__ == "__main__":
    run_test()
