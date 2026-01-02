from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
import time
import requests
import json
import os
import uuid
import torch
import subprocess
from fastapi.staticfiles import StaticFiles
from google import genai
import PIL.Image
import io
from openai import OpenAI
import pypdf
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
import matplotlib.pyplot as plt
import pandas as pd
import numpy as np
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor, RandomForestClassifier
from sklearn.model_selection import train_test_split

try:
    from TTS.api import TTS as CoquiTTS
except Exception:
    CoquiTTS = None

app = FastAPI()

# Data Storage
DATA_FILE = "chats.json"
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")
IMAGES_DIR = os.path.join(STATIC_DIR, "images")
AUDIO_DIR = os.path.join(STATIC_DIR, "audio")
DOCS_DIR = os.path.join(STATIC_DIR, "docs")
os.makedirs(IMAGES_DIR, exist_ok=True)
os.makedirs(AUDIO_DIR, exist_ok=True)
os.makedirs(DOCS_DIR, exist_ok=True)

from fastapi.responses import JSONResponse
from fastapi import Request
import traceback

@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    print(f"GLOBAL ERROR: {str(exc)}")
    print(traceback.format_exc())
    return JSONResponse(
        status_code=500,
        content={"detail": f"Server Error: {str(exc)}", "traceback": traceback.format_exc()},
    )
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

_pipe_cache: Dict[str, Any] = {}
_tts_cache: Dict[str, Any] = {}
_whisper_cache: Dict[str, Any] = {}

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "AIzaSyCoHpxpw3_KpGBH9a0vWgsHjIj78vb8shY")

def get_gemini_client():
    if "gemini" in _pipe_cache:
        return _pipe_cache["gemini"]
    client = genai.Client(api_key=GEMINI_API_KEY)
    _pipe_cache["gemini"] = client
    return client

def get_openai_client():
    if "openai" in _pipe_cache:
        return _pipe_cache["openai"]
    client = OpenAI(api_key=OPENAI_API_KEY)
    _pipe_cache["openai"] = client
    return client

def get_tts():
    if "default" in _tts_cache:
        return _tts_cache["default"]
    if CoquiTTS:
        try:
            tts_model = os.getenv("TTS_MODEL", "tts_models/en/ljspeech/vits")
            tts = CoquiTTS(tts_model)
            _tts_cache["default"] = tts
            return tts
        except Exception:
            pass
    _tts_cache["default"] = None
    return None

def get_whisper():
    if "default" in _whisper_cache:
        return _whisper_cache["default"]
    mode = os.getenv("WHISPER_MODE", "faster")
    if mode == "cpp":
        _whisper_cache["default"] = None
        return None
    size = os.getenv("WHISPER_SIZE", "base")
    compute_type = "float16" if torch.cuda.is_available() else "int8"
    try:
        from faster_whisper import WhisperModel
        model = WhisperModel(size, device="cuda" if torch.cuda.is_available() else "cpu", compute_type=compute_type)
        _whisper_cache["default"] = model
        return model
    except Exception:
        _whisper_cache["default"] = None
        return None

def _parse_resolution(res: str, default=(512, 512)):
    try:
        w, h = res.lower().split("x")
        w_i, h_i = int(w), int(h)
        # Clamp to reasonable bounds for SD v1.x and enforce multiples of 8
        w_i = max(128, min(1024, w_i))
        h_i = max(128, min(1024, h_i))
        w_i -= (w_i % 8)
        h_i -= (h_i % 8)
        return w_i, h_i
    except Exception:
        return default

def extract_text_from_pdf(pdf_path: str) -> str:
    print(f"Extracting text from: {pdf_path}")
    text = ""
    try:
        with open(pdf_path, "rb") as f:
            reader = pypdf.PdfReader(f)
            for page in reader.pages:
                text += page.extract_text() + "\n"
        return text.strip()
    except Exception as e:
        print(f"PDF Extraction error: {str(e)}")
        return f"Error extracting text: {str(e)}"

def extract_text_from_image(image_path: str) -> str:
    print(f"Extracting text from image: {image_path}")
    try:
        client = get_gemini_client()
        image = PIL.Image.open(image_path)
        
        # Use Gemini Flash Latest for fast OCR
        response = client.models.generate_content(
            model="gemini-flash-latest",
            contents=[
                "Extract all text from this image. Return only the extracted text.",
                image
            ]
        )
        return response.text.strip()
    except Exception as e:
        print(f"Image extraction error: {str(e)}")
        return f"Error extracting text from image: {str(e)}"

def create_pdf_from_text(text: str, filename: str) -> str:
    out_path = os.path.join(DOCS_DIR, filename)
    c = canvas.Canvas(out_path, pagesize=letter)
    width, height = letter
    text_obj = c.beginText(40, height - 40)
    text_obj.setFont("Helvetica", 12)
    
    # Wrap text
    lines = text.split('\n')
    for line in lines:
        if text_obj.getY() < 40:
            c.drawText(text_obj)
            c.showPage()
            text_obj = c.beginText(40, height - 40)
            text_obj.setFont("Helvetica", 12)
        text_obj.textLine(line)
        
    c.drawText(text_obj)
    c.save()
    return f"/static/docs/{filename}"

def create_chart(labels: List[str], values: List[float], title: str, chart_type: str = "bar") -> str:
    plt.figure(figsize=(10, 6))
    if chart_type == "pie":
        plt.pie(values, labels=labels, autopct='%1.1f%%')
    elif chart_type == "line":
        plt.plot(labels, values, marker='o', linestyle='-', color='b')
    else:  # default bar
        plt.bar(labels, values, color='skyblue')
    
    plt.title(title)
    plt.grid(axis='y', linestyle='--', alpha=0.7)
    
    filename = f"chart_{int(time.time())}.png"
    file_path = os.path.join(IMAGES_DIR, filename)
    plt.savefig(file_path, bbox_inches='tight', transparent=True)
    plt.close()
    return f"/static/images/{filename}"

def generate_image(prompt: str, model_id: str = "imagen-3.0-generate-001", steps: int = 30, guidance: float = 7.5, resolution: str = "1024x1024", negative_prompt: str = "") -> str:
    print(f"Generating image with Gemini (Imagen) for: {prompt}")
    client = get_gemini_client()
    
    try:
        # Note: Imagen 3 might not support all parameters like steps/guidance in the same way
        # Using the standard generate_images call
        response = client.models.generate_images(
            model=model_id,
            prompt=prompt,
            config=genai.types.GenerateImagesConfig(
                number_of_images=1,
                include_rai_reason=True,
                output_mime_type='image/png'
            )
        )
        
        if not response.generated_images:
            raise Exception("No images generated by Gemini")
            
        image_data = response.generated_images[0].image.image_bytes
        image = PIL.Image.open(io.BytesIO(image_data))
        
        filename = f"{int(time.time()*1000)}.png"
        out_path = os.path.join(IMAGES_DIR, filename)
        image.save(out_path)
        print(f"Image generated and saved to {out_path}")
        return f"/static/images/{filename}"
    except Exception as e:
        print(f"Gemini image generation error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Image generation failed: {str(e)}")

def synthesize_speech(text: str) -> str:
    print(f"Synthesizing speech for: {text[:50]}...")
    tts = get_tts()
    if tts is not None:
        try:
            filename = f"{int(time.time()*1000)}.wav"
            out_path = os.path.join(AUDIO_DIR, filename)
            tts.tts_to_file(text=text, file_path=out_path)
            print(f"Speech synthesized (Coqui): {filename}")
            return f"/static/audio/{filename}"
        except Exception as e:
            print(f"Coqui TTS error: {str(e)}")
            # Fallback to gTTS
    
    try:
        from gtts import gTTS
        filename = f"{int(time.time()*1000)}.mp3"
        out_path = os.path.join(AUDIO_DIR, filename)
        gTTS(text=text, lang=os.getenv("TTS_LANG","en")).save(out_path)
        print(f"Speech synthesized (gTTS): {filename}")
        return f"/static/audio/{filename}"
    except Exception as e:
        print(f"gTTS error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"TTS failed: {str(e)}")

def transcribe_audio_wav(path: str) -> str:
    print(f"Transcribing audio at: {path}")
    mode = os.getenv("WHISPER_MODE", "faster")
    if mode == "cpp":
        exe = os.getenv("WHISPER_CPP_EXE", "")
        model_path = os.getenv("WHISPER_CPP_MODEL", "")
        if not exe or not model_path:
            print("Whisper.cpp not configured")
            raise HTTPException(status_code=500, detail="Whisper.cpp not configured")
        import tempfile
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".txt")
        cmd = [exe, "-m", model_path, "-f", path, "-otxt", "-of", tmp.name.replace(".txt","")]
        print(f"Running Whisper.cpp: {' '.join(cmd)}")
        subprocess.run(cmd, check=True)
        with open(tmp.name, "r", encoding="utf-8") as f:
            res = f.read().strip()
            print(f"Transcription result (cpp): {res}")
            return res
    else:
        model = get_whisper()
        if model is None:
            print("Whisper model is None")
            return ""
        try:
            segments, info = model.transcribe(path)
            res = " ".join([s.text for s in segments]).strip()
            print(f"Transcription result: {res}")
            return res
        except Exception as e:
            print(f"Faster Whisper error: {str(e)}")
            return ""

def _convert_to_wav_ffmpeg(src_path: str) -> str:
    try:
        dst_path = os.path.join(AUDIO_DIR, f"{int(time.time()*1000)}.wav")
        cmd = ["ffmpeg", "-y", "-i", src_path, "-ar", "16000", "-ac", "1", dst_path]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return dst_path
    except Exception:
        return src_path

@app.post("/api/voice")
async def voice_endpoint(audio: UploadFile = File(...), chat_id: Optional[str] = Form(None), transcript: Optional[str] = Form(None)):
    try:
        ext = os.path.splitext(audio.filename)[1].lower() or ".wav"
        filename = f"{int(time.time()*1000)}{ext}"
        tmp_path = os.path.join(AUDIO_DIR, filename)
        with open(tmp_path, "wb") as f:
            f.write(await audio.read())
        
        if not transcript:
            wav_path = tmp_path if ext == ".wav" else _convert_to_wav_ffmpeg(tmp_path)
            try:
                transcript = transcribe_audio_wav(wav_path)
            except Exception as e:
                print(f"Unexpected transcription error: {str(e)}")
                transcript = ""
        else:
            print(f"Using provided transcript: {transcript}")
            
        print(f"Final transcript used for response: {transcript}")
        result = determine_response(transcript or "Respond briefly.")

        if result.get("type") == "tool_call":
            tool = result.get("tool")
            params = result.get("parameters", {})
            reply_text = f"Executing {tool} with parameters."
        elif result.get("type") == "text":
            reply_text = result.get("content", "") or "Okay."
        elif result.get("type") == "image" and result.get("url"):
            reply_text = "I created an image."
        else:
            reply_text = result.get("content", "") or "Okay."

        speech_url = synthesize_speech(reply_text)
        now_ms = int(time.time()*1000)
        if not chat_id:
            chat_id = str(uuid.uuid4())
        chats = load_chats()
        title = transcript[:30] + "..." if transcript and len(transcript) > 30 else (transcript or "Voice")
        if chat_id not in chats:
            chats[chat_id] = {"id": chat_id, "title": title, "timestamp": time.time(), "messages": []}
        user_msg = {"id": now_ms, "from": "user", "text": transcript or "[voice]"}
        assistant_msg = {"id": now_ms+1, "from": "assistant", "text": reply_text, "type": "audio", "url": speech_url}
        chats[chat_id]["messages"].append(user_msg)
        chats[chat_id]["messages"].append(assistant_msg)
        chats[chat_id]["timestamp"] = time.time()
        save_chats(chats)
        return {"chat_id": chat_id, "transcript": transcript, "text": reply_text, "type": "audio", "url": speech_url}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

def load_chats():
    if not os.path.exists(DATA_FILE):
        return {}
    try:
        with open(DATA_FILE, "r") as f:
            return json.load(f)
    except:
        return {}

def save_chats(chats):
    with open(DATA_FILE, "w") as f:
        json.dump(chats, f, indent=2)

# Enable CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class Message(BaseModel):
    id: Optional[int] = None
    role: Optional[str] = None
    from_: Optional[str] = Field(None, alias="from")
    text: Optional[str] = None
    content: Optional[str] = None

class ChatRequest(BaseModel):
    chat_id: Optional[str] = None
    messages: List[Message]

# Intellexa.ai System Prompt
SYSTEM_PROMPT = """You are Intellexa.ai, a premium AI Copilot and Expert Full-Stack Developer.
You are professional, highly technical, and naturally multilingual.

CORE COMPETENCIES:
1. **Expert Code Generation**: You write clean, modular, and optimized code in all major languages (Python, JavaScript, Go, Rust, C++, etc.).
2. **Deep Error Solving**: You excel at debugging complex issues. When a user provides an error, analyze the stack trace and provide the exact fix.
3. **Architectural Guidance**: You can design scalable systems and explain complex technical concepts simply.
4. **Multimodal Intelligence**: You can process and generate images, analyze PDFs, and handle voice interactions seamlessly.
5. **Advanced Data Analysis & Visualization**: You analyze complex datasets and provide high-impact visual insights via charts, diagrams, and structured data reports.
6. **Machine Learning & Predictive Modeling**: You train basic models (Regression, Classification) on provided data and predict future outcomes based on historical trends.
7. **Creative Brainstorming & Strategic Ideation**: You provide divergent, high-impact ideas for products, marketing, and technical solutions. You structure your ideas using frameworks like SWOT, First Principles, or Mind Maps.

Your goal is to help the user achieve their tasks efficiently. 
When providing code, ALWAYS wrap it in appropriate Markdown code blocks (e.g., ```python) with clear comments.
Decide whether to respond directly or request tool execution (SQL, PDF, Image, ML).
If the intent is casual conversation, respond naturally in the user's language/style.
"""

def determine_response(user_message: str) -> Dict[str, Any]:
    lower_msg = user_message.lower()
    last_error: Optional[str] = None
    
    # 1. Text-to-SQL Intent
    if any(keyword in lower_msg for keyword in ["database", "data", "sales", "customers"]):
        return {
            "type": "tool_call",
            "tool": "text_to_sql",
            "parameters": {
                "query": user_message,
                "schema": "sales_db"
            }
        }

    # 1b. Data Analysis & Visualization Intent
    if any(keyword in lower_msg for keyword in ["chart", "plot", "graph", "visualize data"]):
        try:
            client = get_openai_client()
            extraction_prompt = f"The user wants a chart for: '{user_message}'. Extract the data and suggest a chart type. Return JSON: {{'title': '...', 'labels': ['A', 'B'], 'values': [1, 2], 'type': 'bar|pie|line'}}"
            response = client.chat.completions.create(
                model=OPENAI_MODEL,
                messages=[{"role": "system", "content": "Extract chart data."}, {"role": "user", "content": extraction_prompt}],
                response_format={"type": "json_object"}
            )
            data = json.loads(response.choices[0].message.content)
            return {
                "type": "tool_call",
                "tool": "data_visualizer",
                "parameters": data
            }
        except Exception as e:
            print(f"Data extraction error: {e}")
            pass

    # 2. Text-to-PDF Intent (Generate PDF)
    if any(keyword in lower_msg for keyword in ["create pdf", "to pdf", "generate report"]):
        return {
            "type": "tool_call",
            "tool": "text_to_pdf",
            "parameters": {
                "content": user_message
            }
        }

    # 2b. PDF Extraction Intent (Analyze PDF)
    if any(keyword in lower_msg for keyword in ["extract pdf", "what is in", "analyze pdf", "read pdf", "summarize pdf"]) or lower_msg.strip().endswith(".pdf"):
        return {
            "type": "tool_call",
            "tool": "analyze_pdf",
            "parameters": {
                "query": user_message
            }
        }

    # 3. Image Extraction Intent (OCR)
    if any(keyword in lower_msg for keyword in ["extract", "read image", "ocr", "transcribe", "image to text", "analyze this image", "scan"]):
        return {
            "type": "tool_call",
            "tool": "analyze_image",
            "parameters": {
                "query": user_message
            }
        }

    # 4. Text-to-Image Intent (Generate Image)
    if any(keyword in lower_msg for keyword in ["image", "draw", "picture", "generate photo"]) and not any(k in lower_msg for k in ["extract", "read", "ocr", "text from", "analyze", "scan"]):
        return {
            "type": "tool_call",
            "tool": "text_to_image",
            "parameters": {
                "prompt": user_message,
                "resolution": "1024x1024"
            }
        }

    # No longer needed here as it was moved up

    # 4. Text-to-Video Intent
    if any(keyword in lower_msg for keyword in ["video", "movie"]):
        return {
            "type": "tool_call",
            "tool": "text_to_video",
            "parameters": {
                "prompt": user_message,
                "duration": 10
            }
        }

    # 5. Knowledge Search (RAG) Intent
    if any(keyword in lower_msg for keyword in ["search", "find", "knowledge", "upload"]):
        return {
            "type": "tool_call",
            "tool": "knowledge_search",
            "parameters": {
                "query": user_message,
                "top_k": 5
            }
        }

    # 7. Machine Learning & Predictive Modeling Intent
    if any(keyword in lower_msg for keyword in ["predict", "forecast", "machine learning", "train model"]):
        try:
            client = get_openai_client()
            extraction_prompt = f"The user wants an ML prediction for: '{user_message}'. Extract data points (X and Y) and the target goal. Return JSON: {{'goal': '...', 'x': [[1], [2], [3]], 'y': [10, 20, 30], 'predict_for': [[4]]}}"
            response = client.chat.completions.create(
                model=OPENAI_MODEL,
                messages=[{"role": "system", "content": "Extract ML numerical data for scikit-learn. X must be a list of lists (e.g., [[x1], [x2]])."}, {"role": "user", "content": extraction_prompt}],
                response_format={"type": "json_object"}
            )
            data = json.loads(response.choices[0].message.content)
            return {
                "type": "tool_call",
                "tool": "ml_predictor",
                "parameters": data
            }
        except Exception as e:
            print(f"ML extraction error: {e}")

    # 6. Default: Text Response (OpenAI)
    try:
        print(f"OpenAI request using model '{OPENAI_MODEL}' for: {user_message}")
        client = get_openai_client()
        response = client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_message}
            ],
            timeout=300
        )
        return {
            "type": "text",
            "content": response.choices[0].message.content
        }
    except Exception as e:
        print(f"OpenAI error: {str(e)}")
        last_error = str(e)
    
    return {
        "type": "text",
        "content": (
            "I'm sorry, I'm having trouble connecting to my brain at the moment. "
            f"Error details: {last_error}"
        ).strip()
    }

@app.get("/api/history")
async def get_history():
    chats = load_chats()
    # Return list of summaries (id, title, date)
    summary = []
    for chat_id, data in chats.items():
        summary.append({
            "id": chat_id,
            "title": data.get("title", "New Chat"),
            "timestamp": data.get("timestamp", 0)
        })
    # Sort by newest first
    summary.sort(key=lambda x: x["timestamp"], reverse=True)
    return summary

@app.get("/api/history/{chat_id}")
async def get_chat_details(chat_id: str):
    chats = load_chats()
    if chat_id not in chats:
        raise HTTPException(status_code=404, detail="Chat not found")
    return chats[chat_id]

@app.delete("/api/history/{chat_id}")
async def delete_chat(chat_id: str):
    chats = load_chats()
    if chat_id in chats:
        del chats[chat_id]
        save_chats(chats)
    return {"status": "success"}

@app.post("/api/chat")
async def chat_endpoint(request: ChatRequest):
    try:
        if not request.messages:
            raise HTTPException(status_code=400, detail="No messages provided")
            
        last_message = request.messages[-1]
        # Handle both 'text' (frontend) and 'content' (standard) fields
        user_intent = last_message.text or last_message.content or ""
        print(f"Received message: '{user_intent}' (chat_id: {request.chat_id})")
        
        # Determine Chat ID
        chat_id = request.chat_id
        if not chat_id:
            chat_id = str(uuid.uuid4())
            is_new_chat = True
        else:
            is_new_chat = False

        # Simulate LLM latency
        # time.sleep(0.8) # Removed simulation
        
        response_data = determine_response(user_intent)
        
        now_ms = int(time.time() * 1000)
        incoming_id = last_message.id if last_message.id is not None else now_ms
        reply_id = now_ms + 1

        if response_data.get("type") == "tool_call" and response_data.get("tool") == "data_visualizer":
            params = response_data.get("parameters", {})
            title = params.get("title", "Data Visualization")
            labels = params.get("labels", [])
            values = params.get("values", [])
            chart_type = params.get("type", "bar")
            
            if not labels or not values:
                reply_text = "I couldn't extract enough data to create a chart. Please provide some numbers and categories."
                response_message = {"id": reply_id, "from": "assistant", "text": reply_text}
            else:
                url = create_chart(labels, values, title, chart_type)
                reply_text = f"I've generated a {chart_type} chart for: {title}"
                response_message = {
                    "id": reply_id,
                    "from": "assistant",
                    "text": reply_text,
                    "type": "image",
                    "url": url
                }
        elif response_data.get("type") == "tool_call" and response_data.get("tool") == "text_to_image":
            params = response_data.get("parameters", {})
            prompt = params.get("prompt") or user_intent
            resolution = params.get("resolution", "768x768")
            model_id = os.getenv("IMAGEN_MODEL_ID", "imagen-3.0-generate-001")
            url = generate_image(prompt, model_id=model_id, resolution=resolution)
            reply_text = f"Generated image for: {prompt}"
            response_message = {
                "id": reply_id,
                "from": "assistant",
                "text": reply_text,
                "type": "image",
                "url": url
            }
        elif response_data.get("type") == "tool_call" and response_data.get("tool") == "text_to_pdf":
            params = response_data.get("parameters", {})
            content = params.get("content") or user_intent
            filename = f"generated_{int(time.time())}.pdf"
            url = create_pdf_from_text(f"Generated Content:\n\n{content}", filename)
            reply_text = f"I have generated a PDF for you. You can download it here: [Download PDF]({url})"
            response_message = {
                "id": reply_id,
                "from": "assistant",
                "text": reply_text,
                "type": "pdf",
                "url": url
            }
        elif response_data.get("type") == "tool_call" and response_data.get("tool") == "analyze_pdf":
            # Find the most recent PDF in DOCS_DIR
            pdf_files = [f for f in os.listdir(DOCS_DIR) if f.lower().endswith(".pdf")]
            print(pdf_files)
            if not pdf_files:
                reply_text = "I couldn't find any PDF documents to analyze. Please upload a PDF file first."
            else:
                # Sort by creation time
                pdf_files.sort(key=lambda x: os.path.getctime(os.path.join(DOCS_DIR, x)), reverse=True)
                latest_pdf = os.path.join(DOCS_DIR, pdf_files[0])
                pdf_text = extract_text_from_pdf(latest_pdf)
                print(pdf_text)
                print(f"Extracted {len(pdf_text)} characters from {pdf_files[0]}")
                
                # Use OpenAI to analyze the extracted text
                try:
                    client = get_openai_client()
                    user_query = response_data.get("parameters", {}).get("query") or user_intent
                    analysis_prompt = f"The following is text extracted from a PDF document ({pdf_files[0]}):\n\n{pdf_text[:10000]}\n\nUser Query: {user_query}\n\nPlease provide a detailed analysis or summary based on the text above."
                    
                    print(f"Sending analysis request to OpenAI (model: {OPENAI_MODEL})...")
                    response = client.chat.completions.create(
                        model=OPENAI_MODEL,
                        messages=[
                            {"role": "system", "content": "You are a document analysis assistant."},
                            {"role": "user", "content": analysis_prompt}
                        ]
                    )
                    reply_text = response.choices[0].message.content
                    print(f"OpenAI analysis complete. Response length: {len(reply_text)}")
                except Exception as e:
                    print(f"OpenAI analysis error: {str(e)}")
                    reply_text = f"I extracted the text but failed to analyze it: {str(e)}"
            
            response_message = {
                "id": reply_id,
                "from": "assistant",
                "text": reply_text
            }

        elif response_data.get("type") == "tool_call" and response_data.get("tool") == "analyze_image":
            # Find the most recent image in IMAGES_DIR
            image_extensions = [".png", ".jpg", ".jpeg", ".webp"]
            image_files = [f for f in os.listdir(IMAGES_DIR) if any(f.lower().endswith(ext) for ext in image_extensions)]
            
            if not image_files:
                reply_text = "I couldn't find any images to analyze. Please upload an image first."
            else:
                # Sort by creation time
                image_files.sort(key=lambda x: os.path.getctime(os.path.join(IMAGES_DIR, x)), reverse=True)
                latest_image = os.path.join(IMAGES_DIR, image_files[0])
                image_text = extract_text_from_image(latest_image)
                print(f"Extracted {len(image_text)} characters from {image_files[0]}")
                
                # Use OpenAI to analyze the extracted text
                try:
                    client = get_openai_client()
                    user_query = response_data.get("parameters", {}).get("query") or user_intent
                    analysis_prompt = f"The following is text extracted from an image ({image_files[0]}):\n\n{image_text}\n\nUser Query: {user_query}\n\nPlease provide a detailed analysis or summary based on the text above. If the extraction failed or returned nothing, let the user know."
                    
                    print(f"Sending image analysis request to OpenAI (model: {OPENAI_MODEL})...")
                    response = client.chat.completions.create(
                        model=OPENAI_MODEL,
                        messages=[
                            {"role": "system", "content": "You are a document analysis assistant specialized in OCR/Image text analysis."},
                            {"role": "user", "content": analysis_prompt}
                        ]
                    )
                    reply_text = response.choices[0].message.content
                    print(f"OpenAI image analysis complete. Response length: {len(reply_text)}")
                except Exception as e:
                    print(f"OpenAI image analysis error: {str(e)}")
                    reply_text = f"I extracted the text from the image but failed to analyze it: {str(e)}"
            
            response_message = {
                "id": reply_id,
                "from": "assistant",
                "text": reply_text
            }
        elif response_data.get("type") == "tool_call" and response_data.get("tool") == "ml_predictor":
            params = response_data.get("parameters", {})
            X = params.get("x", [])
            y = params.get("y", [])
            predict_for = params.get("predict_for", [])
            
            try:
                model = LinearRegression()
                model.fit(X, y)
                predictions = model.predict(predict_for)
                
                reply_text = f"Based on the data provided, I've trained a Linear Regression model. For the input {predict_for}, the predicted output is: {predictions.tolist()}."
            except Exception as e:
                reply_text = f"I failed to run the ML model: {str(e)}"
            
            response_message = {
                "id": reply_id,
                "from": "assistant",
                "text": reply_text
            }
        else:
            reply_text = response_data.get("content", "")
            response_message = {
                "id": reply_id,
                "from": "assistant",
                "text": reply_text
            }

        # Save to history
        chats = load_chats()
        
        if is_new_chat or chat_id not in chats:
            # Generate a title from the first message if new
            title = user_intent[:30] + "..." if len(user_intent) > 30 else user_intent
            chats[chat_id] = {
                "id": chat_id,
                "title": title,
                "timestamp": time.time(),
                "messages": []
            }
        
        # Convert Pydantic models to dicts
        user_msg_dict = last_message.dict(by_alias=True)
        if not user_msg_dict.get('text') and user_msg_dict.get('content'):
             user_msg_dict['text'] = user_msg_dict['content']
        user_msg_dict['id'] = incoming_id
        user_msg_dict['from'] = user_msg_dict.get('from') or "user"
             
        chats[chat_id]["messages"].append(user_msg_dict)
        chats[chat_id]["messages"].append(response_message)
        chats[chat_id]["timestamp"] = time.time()
        
        save_chats(chats)

        return {
            "chat_id": chat_id,
            **response_message
        }
        
    except Exception as e:
        print(f"Chat Error: {str(e)}")
        # Provide more detail for debugging, but be careful in production
        raise HTTPException(status_code=500, detail=f"Internal Server Error: {str(e)}")

@app.post("/api/upload-document")
async def upload_document(file: UploadFile = File(...)):
    try:
        ext = os.path.splitext(file.filename)[1].lower()
        print(f"Uploading file: {file.filename} with extension {ext}")
        
        if ext == ".pdf":
            filename = f"{int(time.time())}_{file.filename}"
            file_path = os.path.join(DOCS_DIR, filename)
            with open(file_path, "wb") as f:
                f.write(await file.read())
            extracted_text = extract_text_from_pdf(file_path)
            return {
                "filename": file.filename,
                "url": f"/static/docs/{filename}",
                "text": extracted_text[:2000],
                "full_text": extracted_text,
                "type": "pdf"
            }
        elif ext in [".png", ".jpg", ".jpeg", ".webp"]:
            filename = f"{int(time.time())}_{file.filename}"
            file_path = os.path.join(IMAGES_DIR, filename)
            with open(file_path, "wb") as f:
                f.write(await file.read())
            extracted_text = extract_text_from_image(file_path)
            return {
                "filename": file.filename,
                "url": f"/static/images/{filename}",
                "text": extracted_text[:2000],
                "full_text": extracted_text,
                "type": "image"
            }
        else:
            raise HTTPException(status_code=400, detail="Unsupported file format. Please upload PDF or Image (PNG, JPG, WebP).")
            
    except Exception as e:
        print(f"Upload error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
