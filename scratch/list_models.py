import os
import config
from google import genai

def list_models():
    api_key = os.environ.get("GEMINI_API_KEY", config.OPENAI_API_KEY)
    if not api_key:
        print("No GEMINI_API_KEY found.")
        return
        
    client = genai.Client(api_key=api_key)
    print("Available Models:")
    for m in client.models.list():
        print(f"- {m.name}")

if __name__ == "__main__":
    list_models()
