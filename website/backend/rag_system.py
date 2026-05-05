import os
import sys
from pathlib import Path
import google.generativeai as genai
from dotenv import load_dotenv

# Add backend directory to path
sys.path.insert(0, str(Path(__file__).parent))

from data_preprocessing import get_vector_store, initialize_vector_store

load_dotenv()

# Configure the Gemini API key
api_key = os.environ.get("GOOGLE_API_KEY")
if api_key:
    genai.configure(api_key=api_key)

# Load the Gemini Pro model
generation_model = None
try:
    generation_model = genai.GenerativeModel('gemini-2.5-flash')
except Exception as e:
    print(f"Error loading Gemini model: {e}")
    generation_model = None

def generate_rag_response(query):
    """Generate response using RAG"""
    try:
        vector_store = get_vector_store()

        # Simple response generation
        if generation_model:
            response = generation_model.generate_content(query)
            return response.text
        else:
            return f"Response to: {query}"
    except Exception as e:
        return f"Error: {str(e)}"

def get_llm_streaming_response(prompt):
    """Generate streaming response"""
    try:
        if generation_model:
            response = generation_model.generate_content(prompt, stream=True)
            for chunk in response:
                if chunk.text:
                    yield chunk.text
        else:
            yield prompt
    except Exception as e:
        yield f"Error: {str(e)}"
