import os
import config
from google import genai
from google.genai import types

def test_generate():
    api_key = os.environ.get("GEMINI_API_KEY", config.OPENAI_API_KEY)
    client = genai.Client(api_key=api_key)
    
    print("Testing generate_images...")
    try:
        res = client.models.generate_images(
            model='gemini-3.1-flash-image-preview',
            prompt='A simple red apple.',
            config=types.GenerateImagesConfig(number_of_images=1)
        )
        print("Success!", type(res))
        return
    except Exception as e:
        print("generate_images failed:", e)

    print("Testing generate_content...")
    try:
        res = client.models.generate_content(
            model='gemini-3.1-flash-image-preview',
            contents='Generate an image of a simple red apple.',
        )
        print("Success! Response contains images:", any(p.inline_data for c in res.candidates for p in c.content.parts if p.inline_data))
    except Exception as e:
        print("generate_content failed:", e)

if __name__ == "__main__":
    test_generate()
