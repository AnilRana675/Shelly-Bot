import os
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("GOOGLE_API_KEY")
if not api_key:
    print("Error: GOOGLE_API_KEY not found.")
    exit(1)

genai.configure(api_key=api_key)
print(f"GenAI Version: {genai.__version__}")

models_to_test = [
    "gemini-1.5-flash-002",
    "gemini-1.5-pro-002",
    "gemini-1.5-flash",
    "gemini-pro"
]

print(f"GenAI Version: {genai.__version__}")

print("\n--- Listing Available Models ---")
try:
    for m in genai.list_models():
        print(f"Found: {m.name}")
except Exception as e:
    print(f"Error listing: {e}")

print("\n--- Testing Gemini 2.5 Flash ---")
try:
    model = genai.GenerativeModel("gemini-2.5-flash")
    response = model.generate_content("Hello")
    print(f"SUCCESS: {response.text}")
except Exception as e:
    print(f"FAILED: {e}")
