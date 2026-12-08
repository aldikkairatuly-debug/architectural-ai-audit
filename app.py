import hashlib
import io
import os
import time
from datetime import datetime
from PIL import Image, ImageStat
import streamlit as st
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

MODEL = "gemini-3.8-flash"

st.set_page_config(
    page_title="Architectural AI Audit | ArchiTech Studio",
    page_icon="🏛️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ==========================================
# СТИЛИЗАЦИЯ (CSS)
# ==========================================
st.markdown(
    """
    <style>
    .stApp {
        background-color: #f6f7f9;
        background-image:
            linear-gradient(to right, rgba(30, 41, 59, 0.04) 1px, transparent 1px),
            linear-gradient(to bottom, rgba(30, 41, 59, 0.04) 1px, transparent 1px);
        background-size: 28px 28px;
    }
    section[data-testid="stSidebar"] {
        background: linear-gradient(180deg, #16202e 0%, #1e293b 100%);
    }
    section[data-testid="stSidebar"] * {
        color: #f1f5f9 !important;
    }
    .hero-card {
        background: linear-gradient(135deg, #16202e 0%, #243447 60%, #2d435c 100%);
        padding: 24px 28px;
        border-radius: 16px;
        color: #ffffff;
        margin-bottom: 18px;
        box-shadow: 0 10px 25px rgba(15, 23, 42, 0.12);
    }
    .hero-badge {
        display: inline-block;
        background: rgba(217, 119, 6, 0.22);
        color: #fbbf24;
        border: 1px solid rgba(251, 191, 36, 0.4);
        padding: 4px 12px;
        border-radius: 999px;
        font-size: 12px;
        font-weight: 600;
        margin-bottom: 8px;
    }
    .hero-title {
        font-size: 26px;
        font-weight: 700;
        margin: 0 0 6px 0;
        color: #ffffff;
        line-height: 1.25;
    }
    .hero-sub {
        font-size: 14px;
        color: #cbd5e1;
        margin: 0;
        line-height: 1.5;
    }
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background-color: #ffffff;
        border-radius: 14px !important;
        border: 1px solid #e2e8f0 !important;
        box-shadow: 0 4px 14px rgba(15, 23, 42, 0.04);
        padding: 6px;
    }
    .stButton > button[kind="primary"] {
        background: linear-gradient(135deg, #d97706 0%, #b45309 100%);
        border: none;
        border-radius: 10px;
        font-weight: 600;
    }
    div[data-testid="stChatMessage"] {
        background-color: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        padding: 12px 16px;
    }
    #MainMenu, footer {
        visibility: hidden;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

api_key = st.secrets.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY")


def hash_pw(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


DEFAULT_USERS = {
    "student": {
        "name": "Студент Архитектуры (2 курс)",
        "role": "Студент KazGASA",
        "password_hash": hash_pw("arch2026"),
    },
    "architech": {
        "name": "Команда ArchiTech",
        "role": "Разработчик / АЖиОЗ 25-14",
        "password_hash": hash_pw("admin2026"),
    },
    "expert": {
        "name": "Преподаватель / Эксперт",
        "role": "Проверяющий",
        "password_hash": hash_pw("expert2026"),
    },
    "guest_acc": {
        "name": "Гостевой аккаунт",
        "role": "Гость",
        "password_hash": hash_pw("1234"),
    },
}

st.session_state.setdefault("users_db", DEFAULT_USERS.copy())
st.session_state.setdefault("auth_user", None)
st.session_state.setdefault("chat_messages", [])
st.session_state.setdefault("chat_attached_img", None)
st.session_state.setdefault("done_keys", set())
st.session_state.setdefault("running", False)
st.session_state.setdefault("btn_locked", False)
st.session_state.setdefault("active_key", None)


@st.cache_resource
def get_client(key: str) -> genai.Client:
    return genai.Client(api_key=key)


def fit_img(pil_img: Image.Image, max_side: int = 768) -> Image.Image:
    img_copy = pil_img.convert("RGB")
    if max(img_copy.size) > max_side:
        img_copy.thumbnail((max_side, max_side), Image.Resampling.BILINEAR)
    return img_copy


def analyze_image_quality(pil_img: Image.Image) -> dict:
    rgb = pil_img.convert("RGB")
    w, h = rgb.size
    stat = ImageStat.Stat(rgb)
    brightness = sum(stat.mean) / 3.0
    contrast = sum(stat.stddev) / 3.0
    warnings = []
    if min(w, h) < 400:
        warnings.append("low_res")
    if brightness < 65:
        warnings.append("too_dark")
    elif brightness > 242 and contrast < 25:
        warnings.append("overexposed")
    if contrast < 22:
        warnings.append("low_contrast")
    return {
        "width": w,
        "height": h,
        "brightness": round(brightness, 1),
        "contrast": round(contrast, 1),
        "warnings": warnings,
    }


def _is_retryable_error(err: Exception) -> bool:
    if isinstance(err, genai_errors.ServerError):
        return True
    msg = str(err).upper()
    return any(
        code in msg
        for code in ("503", "429", "500", "502", "504", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "OVERLOADED")
    )


def ask_once(contents: list, temp: float = 0.25, status_container=None, lang: str = "Русский") -> str:
    client = get_client(api_key)
    last_err = None
    for attempt in range(2):
        try:
            if status_container is not None and attempt > 0:
                msg = (
                    "• Сервер жүктемелі, қайта сұрау..."
                    if lang == "Қазақша"
                    else "• Сервер перегружен, быстрый повтор..."
                )
                status_container.write(msg)
            resp = client.models.generate_content(
                model=MODEL,
                contents=contents,
                config=types.GenerateContentConfig(temperature=temp),
            )
            if getattr(resp, "text", None) and resp.text.strip():
                return resp.text.strip()
            raise RuntimeError("Пустой ответ от модели.")
        except Exception as e:
            last_err = e
            if _is_retryable_error(e) and attempt == 0:
                time.sleep(0.3)
                continue
            break
    raise RuntimeError(
        f"Сервер ИИ временно перегружен ({type(last_err).__name__}). Повторите через несколько секунд."
    )


def stream_reply(contents: list, temp: float = 0.4):
    client = get_client(api_key)
    last_err = None
    for attempt in range(2):
        try:
            got = False
            for chunk in client.models.generate_content_stream(
                model=MODEL,
                contents=contents,
                config=types.GenerateContentConfig(temperature=temp),
            ):
                chunk_text = getattr(chunk, "text", None)
                if chunk_text:
                    got = True
                    yield chunk_text
            if got:
                return
            raise RuntimeError("Пустой поток ответа от модели.")
        except Exception as e:
            last_err = e
            if _is_retryable_error(e) and attempt == 0:
                time.sleep(0.3)
                continue
            break
    raise RuntimeError(
        f"Сервер ИИ временно перегружен ({type(last_err).__name__}). Повторите через несколько секунд."
    )


TEXTS = {
    "Русский": {
        "nav_title": "Разделы платформы",
        "badge": "ARCHITECTURAL AI STUDIO • СНиП / ҚНжЕ / ҚР ЕЖ",
        "pages": [
            "🏛️ Экспресс-аудит планировки",
            "💬 ИИ-ассистент архитектора",
            "📐 Шпаргалка норм ҚНжЕ
