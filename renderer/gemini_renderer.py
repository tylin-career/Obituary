import logging
import os
from pathlib import Path
from PIL import Image
from google import genai
from google.genai import types

import config

logger = logging.getLogger(__name__)

def generate_obituary_image(text_data: dict) -> bytes:
    """
    Step 2: Uses Gemini Image Generation API to create the final obituary image.
    Combines the style prompt with the generated text from Step 1.
    """
    # 1. Format the text data from Step 1 into a plain string
    formatted_text = _format_text_for_prompt(text_data)
    
    # 2. Load the style prompt
    prompt_path = Path(__file__).parent / "gemini_style_prompt.txt"
    with open(prompt_path, "r", encoding="utf-8") as f:
        style_prompt = f.read()
        
    # 3. Combine them
    final_prompt = style_prompt.replace("[OBITUARY_TEXT_PLACEHOLDER]", formatted_text)
    
    # 4. Call Gemini API
    # Ensure API key is set in environment or config
    api_key = os.environ.get("GEMINI_API_KEY", config.OPENAI_API_KEY) # Fallback to openai key if user reused the env var, though they should have a GEMINI_API_KEY
    if not api_key:
        raise ValueError("GEMINI_API_KEY is not set.")
        
    client = genai.Client(api_key=api_key)
    
    # 5. Load Reference Image from output/
    # Map template to output reference images
    ref_map = {
        "mountain_green": "1_output.jpg",
        "lotus_gold": "3_output.jpg",
        "mountain_warm": "4_output.jpg"
    }
    template_id = text_data.get("template_id", "mountain_green")
    ref_filename = ref_map.get(template_id, "1_output.jpg")
    ref_image_path = Path("output") / ref_filename
    
    if ref_image_path.exists():
        ref_image = Image.open(ref_image_path)
        logger.info(f"Using reference image style from {ref_image_path}")
        contents = [
            ref_image,
            "Use the visual style, layout, and paper texture of this reference image.",
            final_prompt
        ]
    else:
        logger.warning(f"Reference image {ref_image_path} not found. Generating without style reference.")
        contents = [final_prompt]
    
    logger.info("Calling Gemini API with model: gemini-3.1-flash-image-preview")
    
    gen_config = types.GenerateContentConfig(
        safety_settings=[
            types.SafetySetting(
                category=types.HarmCategory.HARM_CATEGORY_HATE_SPEECH,
                threshold=types.HarmBlockThreshold.BLOCK_NONE,
            ),
            types.SafetySetting(
                category=types.HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT,
                threshold=types.HarmBlockThreshold.BLOCK_NONE,
            ),
            types.SafetySetting(
                category=types.HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT,
                threshold=types.HarmBlockThreshold.BLOCK_NONE,
            ),
            types.SafetySetting(
                category=types.HarmCategory.HARM_CATEGORY_HARASSMENT,
                threshold=types.HarmBlockThreshold.BLOCK_NONE,
            )
        ]
    )
    
    result = client.models.generate_content(
        model='gemini-3.1-flash-image-preview',
        contents=contents,
        config=gen_config
    )
    
    if not result.candidates:
        raise RuntimeError("Gemini API returned no candidates.")
        
    candidate = result.candidates[0]
    if not candidate.content or not getattr(candidate.content, 'parts', None):
        finish_reason = getattr(candidate, 'finish_reason', 'UNKNOWN')
        logger.error("Response content is empty. Finish reason: %s", finish_reason)
        raise RuntimeError(f"Gemini API returned empty content (Finish reason: {finish_reason}). This may be due to safety filters blocking funeral-related content.")
        
    # Find the image part in the response
    image_bytes = None
    for part in candidate.content.parts:
        if part.inline_data:
            image_bytes = part.inline_data.data
            break
            
    if not image_bytes:
        logger.error("Response parts: %s", candidate.content.parts)
        raise RuntimeError("Gemini API generated content but no image was found in the response.")
        
    logger.info("Successfully generated image of size: %d bytes", len(image_bytes))
    
    return image_bytes

def _format_text_for_prompt(data: dict) -> str:
    """Converts the Step 1 JSON dictionary into a readable text format for the image prompt."""
    parts = []
    
    if "header" in data:
        parts.append(f"Header: {data['header']}")
    
    if "title" in data:
        parts.append(f"Title: {data['title']}")
        
    if "body_paragraphs" in data:
        parts.append("Body:")
        for p in data["body_paragraphs"]:
            parts.append(f"  {p}")
            
    if "ceremony_text" in data:
        parts.append(f"Ceremony: {data['ceremony_text']}")
        
    if "thanks_text" in data:
        parts.append(f"Thanks: {data['thanks_text']}")
        
    if "family_groups" in data:
        parts.append("Family:")
        for group in data["family_groups"]:
            role = group.get("role", "")
            names = " ".join(group.get("names", []))
            parts.append(f"  {role}: {names}")
            
    if "sign_off" in data:
        parts.append(f"Sign off: {data['sign_off']}")
        
    if "decline_section" in data:
        parts.append(f"Decline section: {data['decline_section']}")
        
    if "bottom_note" in data:
        parts.append(f"Bottom note: {data['bottom_note']}")
        
    return "\n".join(parts)
