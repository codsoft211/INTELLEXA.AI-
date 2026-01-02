import os
import PIL.Image
from google import genai

GEMINI_API_KEY = "AIzaSyCoHpxpw3_KpGBH9a0vWgsHjIj78vb8shY"

def test_ocr():
    try:
        client = genai.Client(api_key=GEMINI_API_KEY)
        # Use a dummy image if possible, or just try to list models
        models = client.models.list()
        print("Successfully connected to Gemini API.")
        for m in models:
            if "flash" in m.name:
                print(f"Available model: {m.name}")
    except Exception as e:
        print(f"Gemini API Error: {e}")

if __name__ == "__main__":
    test_ocr()
