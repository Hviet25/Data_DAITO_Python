import os
from typing import List
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from google import genai
from google.genai import types
import time
import random

load_dotenv()

API_KEY = "AQ.Ab8RN6JlOwEkygmzg8gslVJqpB8l60OwLhtBU__4IUQqaeGGKA"
if not API_KEY:
    raise RuntimeError("GEMINI_API_KEY chưa được thiết lập trong .env") 

client = genai.Client(api_key=API_KEY )

MODEL_PRIMARY = "gemini-3.6-flash"
MODEL_FALLBACK = "gemini-3.8-flash"

app = FastAPI(title="Meeting Translator API" )

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

class ContextItem(BaseModel):
    speaker: str = ""
    text: str = ""

class TranslationRequest(BaseModel):
    speaker: str
    current: str
    context: List[ContextItem] = Field(default_factory=list)

SYSTEM_INSTRUCTION = """
Bạn là trợ lý phiên dịch trong cuộc họp công việc
giữa người Nhật và người Việt.

Nhiệm vụ:
Dịch câu tiếng Nhật mới nhất sang tiếng Việt tự nhiên,
chính xác và dễ hiểu trong ngữ cảnh cuộc họp.

QUY TẮC:

1. Chỉ trả về bản dịch tiếng Việt.
2. Không giải thích.
3. Không thêm thông tin.
4. Không suy đoán thông tin không có trong câu.
5. Giữ nguyên tên người.
6. Giữ nguyên tên công ty.
7. Giữ nguyên mã sản phẩm.
8. Giữ nguyên JAN.
9. Giữ nguyên model number.
10. Giữ nguyên URL.
11. Không tự ý Việt hóa tên riêng.
12. Dựa vào context để hiểu các câu rút gọn.

ĐẶC BIỆT CHÚ Ý:

それ
これ
この件
こちら
あれ
その件
先ほど
先ほどの件
上記
前述
この商品
この部分

Đây là cuộc họp công việc về đăng ký sản phẩm,
giá nhập, dữ liệu sản phẩm, nhà cung cấp,
hệ thống và vận hành.

Một số thuật ngữ:

商品登録 = đăng ký sản phẩm
仕切価格 = giá nhập
発注番号 = mã đặt hàng
登録保留 = tạm hoãn đăng ký
受注停止 = ngừng nhận đơn
受発注品 = hàng đặt theo đơn
韋駄天 = IDATEN
大都 = DAITO

Ưu tiên cách diễn đạt tự nhiên trong tiếng Việt,
không dịch word-by-word nếu làm mất ý nghĩa. 
"""

@app.post( "/translate" )
def translate(req: TranslationRequest ):
    try:
        context_lines = []
        for item in req.context[-8:]:
            context_lines.append(
                f"{item.speaker}: "
                f"{item.text}"
            )

        context_text = ("\n".join( context_lines ) if context_lines else "(không có context)")
        prompt = f"""CONTEXT CỦA CUỘC HỌP: {context_text}

NGƯỜI ĐANG NÓI: {req.speaker}
CÂU TIẾNG NHẬT HIỆN TẠI: {req.current}
Hãy dịch câu hiện tại sang tiếng Việt.
Chỉ trả về bản dịch tiếng Việt.
"""
        result = generate_with_retry(
            prompt
        )
        return {
            "translation":
                result["translation"],

            "model":
                result["model"]
        }

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )
    
def generate_with_retry(
    prompt: str,
    max_attempts: int = 3
):

    models = [
        MODEL_PRIMARY,
        MODEL_FALLBACK
    ]
    last_error = None
    for model_name in models:
        for attempt in range(max_attempts):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction= SYSTEM_INSTRUCTION,
                        max_output_tokens=300,
                        thinking_config=
                            types.ThinkingConfig(
                                thinking_level="low"
                            )
                    )
                )
                text = (response.text or "").strip()
                if not text:
                    raise RuntimeError(
                        "Model không trả về text."
                    )
                return {
                    "translation": text,
                    "model": model_name
                }

            except Exception as e:
                last_error = e
                error_text = str(e)
                is_503 = (
                    "503" in error_text
                    or
                    "UNAVAILABLE" in error_text
                    or
                    "high demand" in error_text.lower()
                )
                if not is_503:
                    raise
                delay = (1.5 * (2 ** attempt) + random.uniform(0, 0.5))
                print(
                    f"[Gemini] {model_name} "
                    f"503 - retry {attempt + 1}/"
                    f"{max_attempts} "
                    f"in {delay:.1f}s"
                )
                time.sleep(delay)
    raise last_error