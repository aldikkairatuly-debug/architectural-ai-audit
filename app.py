import base64
import hashlib
import io
import json
import os
import time
from datetime import datetime
from PIL import Image, ImageDraw, ImageStat
import streamlit as st
import streamlit.components.v1 as components
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

MODEL = "gemini-3.8-flash"
FALLBACK_MODELS: tuple[str, ...] = ()

st.set_page_config(
    page_title="Architectural AI Audit | ArchiTech Studio",
    page_icon="🏛️",
    layout="wide",
    initial_sidebar_state="expanded",
)


def make_pwa_icon_b64() -> str:
    img = Image.new("RGB", (192, 192), "#16202e")
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([24, 24, 168, 168], radius=32, outline="#fbbf24", width=6)
    draw.polygon([(96, 48), (48, 86), (144, 86)], fill="#fbbf24")
    draw.rectangle([58, 92, 76, 144], fill="#f8fafc")
    draw.rectangle([87, 92, 105, 144], fill="#f8fafc")
    draw.rectangle([116, 92, 134, 144], fill="#f8fafc")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode("ascii")


def inject_pwa_head():
    icon_b64 = make_pwa_icon_b64()
    manifest = {
        "name": "ArchiTech Studio — Экспресс-аудит планировок",
        "short_name": "ArchiTech Audit",
        "start_url": "./",
        "display": "standalone",
        "background_color": "#f6f7f9",
        "theme_color": "#16202e",
        "icons": [
            {
                "src": f"data:image/png;base64,{icon_b64}",
                "sizes": "192x192",
                "type": "image/png",
            }
        ],
    }
    manifest_b64 = base64.b64encode(json.dumps(manifest).encode("utf-8")).decode("ascii")
    components.html(
        f"""
        <script>
        (function() {{
            const doc = window.parent.document;
            if (!doc.querySelector('link[rel="manifest"]')) {{
                const link = doc.createElement('link');
                link.rel = 'manifest';
                link.href = 'data:application/manifest+json;base64,{manifest_b64}';
                doc.head.appendChild(link);
            }}
            if (!doc.querySelector('link[rel="apple-touch-icon"]')) {{
                const appleIcon = doc.createElement('link');
                appleIcon.rel = 'apple-touch-icon';
                appleIcon.href = 'data:image/png;base64,{icon_b64}';
                doc.head.appendChild(appleIcon);
            }}
            let metaTheme = doc.querySelector('meta[name="theme-color"]');
            if (!metaTheme) {{
                metaTheme = doc.createElement('meta');
                metaTheme.name = 'theme-color';
                doc.head.appendChild(metaTheme);
            }}
            metaTheme.content = '#16202e';
        }})();
        </script>
        """,
        height=0,
        width=0,
    )


inject_pwa_head()

# ==========================================
# СТИЛИЗАЦИЯ (CSS + МОБИЛЬНАЯ АДАПТАЦИЯ)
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
    section[data-testid="stSidebar"] h1,
    section[data-testid="stSidebar"] h2,
    section[data-testid="stSidebar"] h3,
    section[data-testid="stSidebar"] label,
    section[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p,
    section[data-testid="stSidebar"] .stMarkdown p {
        color: #f1f5f9 !important;
    }
    section[data-testid="stSidebar"] [data-baseweb="select"] div,
    section[data-testid="stSidebar"] [data-baseweb="select"] span,
    section[data-testid="stSidebar"] [data-baseweb="select"] svg {
        color: #0f172a !important;
        fill: #0f172a !important;
    }
    section[data-testid="stSidebar"] [data-testid="stAlert"] p {
        color: #064e3b !important;
    }
    section[data-testid="stSidebar"] button {
        background-color: #334155 !important;
        color: #f8fafc !important;
        border: 1px solid #475569 !important;
    }
    section[data-testid="stSidebar"] button:hover {
        background-color: #475569 !important;
    }
    button:focus,
    button:focus-visible {
        outline: none !important;
        box-shadow: none !important;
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
    .hero-card h1 {
        margin: 0 0 6px 0;
        font-size: 24px;
        color: #ffffff;
    }
    .hero-card p {
        margin: 0;
        color: #cbd5e1;
        font-size: 14px;
    }
    .result-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        padding: 20px;
        box-shadow: 0 4px 14px rgba(15, 23, 42, 0.04);
    }
    .mobile-pwa-hint {
        background: #eff6ff;
        border: 1px solid #bfdbfe;
        color: #1e3a8a;
        border-radius: 10px;
        padding: 10px 14px;
        font-size: 13px;
        margin-bottom: 14px;
    }
    @media (max-width: 768px) {
        .block-container {
            padding-top: 1.2rem !important;
            padding-left: 0.85rem !important;
            padding-right: 0.85rem !important;
        }
        .hero-card {
            padding: 18px 18px;
            border-radius: 14px;
        }
        .hero-card h1 {
            font-size: 20px;
        }
        .result-card {
            padding: 14px;
            border-radius: 12px;
        }
        div[data-testid="stButton"] > button {
            min-height: 46px;
            font-size: 15px;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def get_api_keys() -> list[str]:
    found: list[str] = []
    for name in ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3"):
        val = os.getenv(name)
        if not val and hasattr(st, "secrets"):
            try:
                val = st.secrets.get(name)
            except Exception:
                val = None
        if val:
            cleaned = str(val).strip()
            if cleaned and cleaned not in found:
                found.append(cleaned)
    return found


@st.cache_resource
def get_client(api_key: str) -> genai.Client:
    return genai.Client(api_key=api_key)


def prepare_image(media_file, max_side: int = 640) -> tuple[Image.Image, dict, str]:
    raw_bytes = media_file.getvalue()
    file_hash = hashlib.md5(raw_bytes).hexdigest()

    pil_img = Image.open(io.BytesIO(raw_bytes))
    rgb = pil_img.convert("RGB")
    w, h = rgb.size

    stat = ImageStat.Stat(rgb)
    brightness = round(sum(stat.mean) / 3.0, 1)
    contrast = round(sum(stat.stddev) / 3.0, 1)

    warnings_list = []
    if min(w, h) < 400:
        warnings_list.append("low_res")
    if brightness < 65:
        warnings_list.append("too_dark")
    elif brightness > 242 and contrast < 25:
        warnings_list.append("overexposed")
    if contrast < 22:
        warnings_list.append("low_contrast")

    resized = rgb.copy()
    if max(resized.size) > max_side:
        resized.thumbnail((max_side, max_side), Image.Resampling.BILINEAR)

    buf = io.BytesIO()
    resized.save(buf, format="JPEG", quality=75, optimize=True)
    jpeg_img = Image.open(io.BytesIO(buf.getvalue()))
    jpeg_img.load()

    meta = {
        "width": w,
        "height": h,
        "brightness": brightness,
        "contrast": contrast,
        "warnings": warnings_list,
    }
    return jpeg_img, meta, file_hash


def _is_retryable_error(err: Exception) -> bool:
    if isinstance(err, genai_errors.ServerError):
        return True
    code = getattr(err, "code", None)
    if code in (500, 502, 503, 504):
        return True
    msg = str(err).upper()
    return any(
        token in msg
        for token in ("503", "500", "502", "504", "UNAVAILABLE", "OVERLOADED", "HIGH DEMAND")
    )


def _is_quota_error(err: Exception) -> bool:
    code = getattr(err, "code", None)
    if code == 429:
        return True
    msg = str(err).upper()
    return "429" in msg or "RESOURCE_EXHAUSTED" in msg or "QUOTA" in msg


def ask_ai(contents: list, temp: float = 0.25) -> tuple[str, int, str]:
    keys = get_api_keys()
    if not keys:
        raise RuntimeError("Не задан GEMINI_API_KEY (или GEMINI_API_KEY_2 / GEMINI_API_KEY_3).")

    start_idx = st.session_state.get("active_key_idx", 0) % len(keys)
    ordered_keys = keys[start_idx:] + keys[:start_idx]
    models_to_try = [MODEL, *FALLBACK_MODELS]

    last_err: Exception | None = None
    quota_hit = False
    overload_hit = False

    for current_model in models_to_try:
        for offset, key in enumerate(ordered_keys):
            real_idx = (start_idx + offset) % len(keys)
            client = get_client(key)
            for attempt in range(2):
                try:
                    resp = client.models.generate_content(
                        model=current_model,
                        contents=contents,
                        config=types.GenerateContentConfig(temperature=temp),
                    )
                    text = (getattr(resp, "text", None) or "").strip()
                    if text:
                        st.session_state["active_key_idx"] = real_idx
                        return text, real_idx + 1, current_model
                    raise RuntimeError("Модель вернула пустой ответ.")
                except Exception as exc:
                    last_err = exc
                    if _is_quota_error(exc):
                        quota_hit = True
                        break
                    if _is_retryable_error(exc):
                        overload_hit = True
                        if attempt == 0:
                            time.sleep(0.5)
                            continue
                        break
                    raise RuntimeError(f"Ошибка запроса к ИИ: {exc}") from exc

        if quota_hit and len(keys) > 1:
            continue
        if not overload_hit:
            break

    if quota_hit:
        raise RuntimeError("Исчерпан лимит запросов (429) по всем доступным API-ключам.")
    if overload_hit:
        raise RuntimeError(f"503 UNAVAILABLE — модель временно перегружена ({type(last_err).__name__}).")
    raise RuntimeError(f"Ошибка запроса к ИИ: {last_err}")


def lock_and_queue_audit():
    if st.session_state.get("current_image") is None:
        st.session_state["audit_error"] = "Сначала загрузите или снимите изображение планировки."
        return
    st.session_state["audit_error"] = ""
    st.session_state["audit_completed"] = True
    st.session_state["pending_audit"] = True


# ==========================================
# ИНИЦИАЛИЗАЦИЯ СОСТОЯНИЯ
# ==========================================
st.session_state.setdefault("active_key_idx", 0)
st.session_state.setdefault("audit_report", "")
st.session_state.setdefault("audit_meta", None)
st.session_state.setdefault("audit_badge", "")
st.session_state.setdefault("audit_error", "")
st.session_state.setdefault("audit_completed", False)
st.session_state.setdefault("pending_audit", False)
st.session_state.setdefault("current_image", None)
st.session_state.setdefault("current_hash", "")
st.session_state.setdefault("chat_messages", [])
st.session_state.setdefault("chat_attached_img", None)


# ==========================================
# БОКОВАЯ ПАНЕЛЬ
# ==========================================
with st.sidebar:
    st.markdown("### 🏛️ ArchiTech Studio")
    st.caption("Экспресс-аудит планировок • СНиП / ҚНжЕ / ҚР ЕЖ")

    lang = st.selectbox("Язык / Тіл", ["Русский", "Қазақша"], index=0)
    keys_count = len(get_api_keys())
    active_num = (st.session_state["active_key_idx"] % max(keys_count, 1)) + 1 if keys_count else 0

    if keys_count:
        st.success(f"API-ключей: {keys_count} (активен #{active_num})")
    else:
        st.warning("API-ключ не задан")

    st.caption("Мобильный доступ (PWA): откройте ссылку с телефона и нажмите «На экран Домой».")

    if st.button("Очистить результаты и чат", key="clear_state_btn", use_container_width=True):
        st.session_state["audit_report"] = ""
        st.session_state["audit_meta"] = None
        st.session_state["audit_badge"] = ""
        st.session_state["audit_error"] = ""
        st.session_state["audit_completed"] = False
        st.session_state["pending_audit"] = False
        st.session_state["chat_messages"] = []
        st.session_state["chat_attached_img"] = None
        st.rerun()


# ==========================================
# ШАПКА
# ==========================================
st.markdown(
    """
    <div class="hero-card">
        <div class="hero-badge">ARCHITECTURAL AI STUDIO • СНиП / ҚНжЕ / ҚР ЕЖ • MOBILE PWA</div>
        <h1>🏛️ ArchiTech Studio — Экспресс-аудит планировок</h1>
        <p>Быстрый анализ планов и консультации по нормам РК (веб-версия и мобильный режим) • Команда ArchiTech (АЖиОЗ 25-14)</p>
    </div>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    """
    <div class="mobile-pwa-hint">
        📱 <b>Мобильное приложение (PWA в Streamlit):</b> сайт адаптирован под смартфоны, поддерживает съёмку плана камерой и добавление на главный экран через меню браузера (<i>«Добавить на главный экран» / «На экран Домой»</i>).
    </div>
    """,
    unsafe_allow_html=True,
)

tab_audit, tab_chat, tab_norms = st.tabs(
    ["🏛️ Экспресс-аудит", "💬 ИИ-ассистент", "📐 Шпаргалка норм РК"]
)


# ==========================================
# ВКЛАДКА 1: ЭКСПРЕСС-АУДИТ
# ==========================================
with tab_audit:
    col_left, col_right = st.columns([1, 1.35], gap="large")

    with col_left:
        st.markdown('<div class="result-card">', unsafe_allow_html=True)
        st.subheader("1. Параметры и чертёж")

        object_type = st.selectbox(
            "Тип объекта / помещения",
            [
                "Квартира / жилая комната",
                "Частный / индивидуальный жилой дом",
                "Общественное / учебное пространство",
                "Офис / коммерческое помещение",
            ],
        )
        focus_area = st.selectbox(
            "Фокус проверки",
            [
                "Комплексный аудит (эргономика + нормы + зонирование)",
                "Проходы, двери и доступность передвижения",
                "Мокрые зоны, кухня и инженерная логика",
                "Свет, инсоляция и функциональное зонирование",
            ],
        )

        input_mode = st.radio(
            "Источник плана",
            ["Загрузить файл (PNG, JPG)", "Снять камерой (мобильный режим)"],
            horizontal=True,
        )

        source_media = None
        if input_mode == "Загрузить файл (PNG, JPG)":
            source_media = st.file_uploader(
                "Загрузите план или эскиз (PNG, JPG)",
                type=["png", "jpg", "jpeg"],
            )
        else:
            source_media = st.camera_input("Сделайте фото чертежа или эскиза")

        if source_media is not None:
            img_obj, meta, file_hash = prepare_image(source_media, max_side=640)
            if file_hash != st.session_state["current_hash"]:
                st.session_state["current_image"] = img_obj
                st.session_state["current_hash"] = file_hash
                st.session_state["audit_meta"] = meta
                st.session_state["audit_report"] = ""
                st.session_state["audit_badge"] = ""
                st.session_state["audit_error"] = ""
                st.session_state["audit_completed"] = False
                st.session_state["pending_audit"] = False

            st.image(st.session_state["current_image"], caption="Подготовленный план", use_container_width=True)

            m1, m2, m3 = st.columns(3)
            m1.metric("Размер", f"{meta['width']}×{meta['height']}")
            m2.metric("Свет", f"{meta['brightness']}/255")
            m3.metric("Контраст", f"{meta['contrast']}")

            if meta["warnings"]:
                st.caption("Особенности снимка: " + ", ".join(meta["warnings"]))

        is_locked = bool(st.session_state.get("audit_completed", False)) or bool(
            st.session_state.get("pending_audit", False)
        )
        if st.session_state.get("pending_audit", False):
            btn_label = "⏳ Анализ запущен..."
        elif st.session_state.get("audit_completed", False):
            btn_label = "✅ Аудит выполнен"
        else:
            btn_label = "🚀 Запустить анализ планировки"

        st.button(
            btn_label,
            key="run_audit_btn",
            type="primary",
            disabled=is_locked,
            on_click=lock_and_queue_audit,
            use_container_width=True,
        )
        st.markdown("</div>", unsafe_allow_html=True)

    with col_right:
        st.markdown('<div class="result-card">', unsafe_allow_html=True)
        st.subheader("2. Экспертное заключение ИИ")

        if st.session_state.get("audit_error"):
            st.error(st.session_state["audit_error"])

        if st.session_state.get("pending_audit", False):
            out_lang = "казахском" if lang == "Қазақша" else "русском"
            prompt = f"""Ты — старший архитектор-эксперт и консультант по строительным нормам и правилам Республики Казахстан (СНиП РК, ҚНжЕ, ҚР ЕЖ), специализирующийся на анализе планировочных решений, эргономике, функциональном зонировании и сценариях повседневного использования пространства.
Язык ответа: {out_lang}.
Тип объекта / помещения: {object_type}.
Фокус проверки: {focus_area}.

Шаг 0 (обязательная проверка изображения): сначала определи, является ли приложенное изображение планом помещения/здания, архитектурным чертежом, строительной схемой или от руки нарисованным эскизом планировки.
Если на изображении НЕ план, НЕ чертёж и НЕ схема планировки (например, случайный предмет, человек, пейзаж, интерфейс, текст без планировки или нечитаемый кадр):
- прямо и кратко напиши, что на изображении не распознан план или чертёж планировки;
- НЕ выдумывай планировочные зоны, проходы, размеры и нарушения норм СНиП / ҚНжЕ / ҚР ЕЖ;
- предложи загрузить или сфотографировать именно план/эскиз помещения (либо задать вопрос в вкладке «ИИ-ассистент»).

Если же на изображении действительно есть план, чертёж или эскиз планировки, проведи подробный, но структурный и не затянутый разбор, опираясь только на то, что реально видно на изображении и указано в параметрах.

Сформируй ответ в 4 чётких разделах:
1. Что изображено на плане и общая логика пространства: опиши зоны, помещения, перегородки, проёмы, мебель, потоки движения и зонирование (приватные, общие и хозяйственно-технические зоны).
2. Потенциальные ошибки, узкие места и вопросы к нормам РК (СНиП / ҚНжЕ / ҚР ЕЖ): укажи эргономические риски, узкие проходы, конфликт открывания дверей, доступ к санузлу/кухне, мокрые и инженерные зоны, освещённость/инсоляцию и безопасность/эвакуацию.
3. Конкретные рекомендации по улучшению: дай практичные архитектурно-планировочные решения по перераспределению зон, эргономике, проходам и выдели приоритетные шаги.
4. Каких данных и размеров не хватает для точной проверки: перечисли недостающие размеры в мм/см, площади, отметки высот, расположение стояков/вентиляции/несущих конструкций и стороны света.

Жёсткие правила: не выдумывай точные размеры, площади, расстояния и градусы, если они не подписаны на плане; если элемент на чертеже неразборчив или спорный — прямо напиши об этом вместо догадок; пиши по делу, без лишней воды и пустых вступлений."""
            with st.spinner("Анализируем планировку..."):
                try:
                    report, key_num, model_used = ask_ai(
                        [prompt, st.session_state["current_image"]], temp=0.25
                    )
                    st.session_state["audit_report"] = report
                    st.session_state["audit_badge"] = f"Модель: {model_used} • Ключ #{key_num}"
                    st.session_state["pending_audit"] = False
                    st.rerun()
                except Exception as exc:
                    st.session_state["pending_audit"] = False
                    st.session_state["audit_completed"] = False
                    st.session_state["audit_error"] = str(exc)
                    st.rerun()

        if st.session_state["audit_report"]:
            if st.session_state["audit_badge"]:
                st.caption(st.session_state["audit_badge"])
            st.markdown(st.session_state["audit_report"])
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            st.download_button(
                "📥 Скачать отчёт (.txt)",
                data=st.session_state["audit_report"],
                file_name=f"audit_report_{stamp}.txt",
                mime="text/plain",
                key="download_report_btn",
            )
        elif not st.session_state.get("audit_error"):
            st.info("Загрузите или снимите чертёж слева и нажмите «Запустить анализ планировки».")

        st.markdown("</div>", unsafe_allow_html=True)


# ==========================================
# ВКЛАДКА 2: ИИ-АССИСТЕНТ
# ==========================================
with tab_chat:
    st.markdown('<div class="result-card">', unsafe_allow_html=True)
    st.subheader("💬 ИИ-ассистент архитектора")

    for m in st.session_state["chat_messages"]:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])

    send_base_img = st.checkbox(
        "Прикладывать текущий план из аудита к вопросам в чате",
        value=False,
    )
    chat_img_file = st.file_uploader(
        "Дополнительное фото/схема для чата (необязательно)",
        type=["png", "jpg", "jpeg"],
        key="chat_uploader",
    )
    if chat_img_file is not None:
        c_img, _, _ = prepare_image(chat_img_file, max_side=640)
        st.session_state["chat_attached_img"] = c_img

    user_msg = st.chat_input("Задайте вопрос по нормам РК или планировке...")
    if user_msg:
        st.session_state["chat_messages"].append({"role": "user", "content": user_msg})
        with st.chat_message("user"):
            st.markdown(user_msg)

        out_lang = "казахском" if lang == "Қазақша" else "русском"
        recent_hist = "\n".join(
            f"{item['role']}: {item['content'][:220]}"
            for item in st.session_state["chat_messages"][-5:]
        )
        aud_ctx = (
            f"\nКонтекст текущего аудита:\n{st.session_state['audit_report'][:500]}"
            if st.session_state["audit_report"]
            else "\nКонтекст текущего аудита: нет."
        )

        sys_chat = f"""Ты — ИИ-ассистент архитектора и эксперт по нормам РК (СНиП, ҚНжЕ, ҚР ЕЖ).
Язык ответа: {out_lang}.
Помогай разбирать планировочные решения, эргономику, инженерно-планировочную логику и нормы РК. Отвечай ясно, структурированно и по делу, без лишней воды. Если не хватает размеров, площадей или исходных данных — не выдумывай их, а прямо укажи, какие данные нужны.{aud_ctx}
Недавняя история диалога:
{recent_hist}
Вопрос пользователя: {user_msg}"""

        payload: list = [sys_chat]
        if st.session_state["chat_attached_img"] is not None:
            payload.append(st.session_state["chat_attached_img"])
        elif send_base_img and st.session_state.get("current_image") is not None:
            payload.append(st.session_state["current_image"])

        with st.chat_message("assistant"):
            with st.spinner("Готовим ответ..."):
                try:
                    reply, key_num, model_used = ask_ai(payload, temp=0.4)
                    st.markdown(reply)
                    st.caption(f"Модель: {model_used} • Ключ #{key_num}")
                    st.session_state["chat_messages"].append({"role": "assistant", "content": reply})
                except Exception as exc:
                    st.error(str(exc))

    st.markdown("</div>", unsafe_allow_html=True)


# ==========================================
# ВКЛАДКА 3: ШПАРГАЛКА НОРМ РК
# ==========================================
with tab_norms:
    st.markdown('<div class="result-card">', unsafe_allow_html=True)
    st.subheader("📐 Ориентиры эргономики и норм РК (СНиП / ҚНжЕ / ҚР ЕЖ)")
    st.table(
        [
            {"Элемент": "Прихожая", "Ориентир": "1400–1500 мм"},
            {"Элемент": "Коридор", "Ориентир": "1000–1200 мм"},
            {"Элемент": "Межкомнатная дверь", "Ориентир": "800–900 мм"},
            {"Элемент": "Дверь санузла (наружу)", "Ориентир": "600–700 мм"},
            {"Элемент": "Лестничный марш", "Ориентир": "900–1000 мм"},
        ]
    )
    st.markdown("</div>", unsafe_allow_html=True)
