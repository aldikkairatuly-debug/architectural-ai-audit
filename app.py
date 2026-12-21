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
FALLBACK_MODELS: tuple[str, ...] = ()

st.set_page_config(
    page_title="Architectural AI Audit | ArchiTech Studio",
    page_icon="🏛️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ==========================================
# СЛОВАРЬ ПЕРЕВОДОВ (RU / KZ)
# ==========================================
TEXTS = {
    "RU": {
        "page_caption": "Экспресс-аудит планировок • СНиП / ҚНжЕ / ҚР ЕЖ",
        "lang_label": "Язык / Тіл",
        "keys_ok": "API-ключей: {count} (активен #{num})",
        "keys_missing": "API-ключ не задан",
        "clear_btn": "Очистить результаты и чат",
        "hero_badge": "ARCHITECTURAL AI STUDIO • СНиП / ҚНжЕ / ҚР ЕЖ",
        "hero_title": "🏛️ ArchiTech Studio — Экспресс-аудит планировок",
        "hero_sub": "Быстрый анализ планов и консультации по нормам РК • Команда ArchiTech (АЖиОЗ 25-14)",
        "tabs": ["🏛️ Экспресс-аудит", "💬 ИИ-ассистент", "📐 Шпаргалка норм РК"],
        "params_title": "1. Параметры и чертёж",
        "obj_label": "Тип объекта / помещения",
        "obj_options": [
            "Квартира / жилая комната",
            "Частный / индивидуальный жилой дом",
            "Общественное / учебное пространство",
            "Офис / коммерческое помещение",
        ],
        "focus_label": "Фокус проверки",
        "focus_options": [
            "Комплексный аудит (эргономика + нормы + зонирование)",
            "Проходы, двери и доступность передвижения",
            "Мокрые зоны, кухня и инженерная логика",
            "Свет, инсоляция и функциональное зонирование",
        ],
        "upload_label": "Загрузите план или эскиз (PNG, JPG)",
        "img_caption": "Подготовленный план",
        "m_size": "Размер",
        "m_light": "Свет",
        "m_contrast": "Контраст",
        "warnings_prefix": "Особенности снимка: ",
        "btn_pending": "⏳ Анализ запущен...",
        "btn_done": "✅ Аудит выполнен",
        "btn_run": "🚀 Запустить анализ планировки",
        "no_image_err": "Сначала загрузите изображение планировки.",
        "report_title": "2. Экспертное заключение ИИ",
        "spinner_audit": "Анализируем планировку...",
        "badge_fmt": "Модель: {model} • Ключ #{key}",
        "download_btn": "📥 Скачать отчёт (.txt)",
        "empty_audit": "Загрузите чертёж слева и нажмите «Запустить анализ планировки».",
        "chat_title": "💬 ИИ-ассистент архитектора",
        "chat_attach_base": "Прикладывать текущий план из аудита к вопросам в чате",
        "chat_upload": "Дополнительное фото/схема для чата (необязательно)",
        "chat_placeholder": "Задайте вопрос по нормам РК или планировке...",
        "spinner_chat": "Готовим ответ...",
        "norms_title": "📐 Ориентиры эргономики и норм РК (СНиП / ҚНжЕ / ҚР ЕЖ)",
        "col_element": "Элемент",
        "col_norm": "Ориентир",
        "norms_rows": [
            {"Элемент": "Прихожая", "Ориентир": "1400–1500 мм"},
            {"Элемент": "Коридор", "Ориентир": "1000–1200 мм"},
            {"Элемент": "Межкомнатная дверь", "Ориентир": "800–900 мм"},
            {"Элемент": "Дверь санузла (наружу)", "Ориентир": "600–700 мм"},
            {"Элемент": "Лестничный марш", "Ориентир": "900–1000 мм"},
        ],
        "prompt_lang": "русском",
        "err_no_keys": "Не задан GEMINI_API_KEY (или GEMINI_API_KEY_2 / GEMINI_API_KEY_3).",
        "err_empty": "Модель вернула пустой ответ.",
        "err_quota": "Исчерпан лимит запросов (429) по всем доступным API-ключам.",
        "err_503": "503 UNAVAILABLE — модель временно перегружена ({err}).",
        "err_req": "Ошибка запроса к ИИ: {err}",
    },
    "KZ": {
        "page_caption": "Жоспарлауларға экспресс-аудит • СНиП / ҚНжЕ / ҚР ЕЖ",
        "lang_label": "Тіл / Язык",
        "keys_ok": "API-кілттер: {count} (белсенді #{num})",
        "keys_missing": "API-кілт көрсетілмеген",
        "clear_btn": "Нәтижелер мен чатты тазалау",
        "hero_badge": "ARCHITECTURAL AI STUDIO • СНиП / ҚНжЕ / ҚР ЕЖ",
        "hero_title": "🏛️ ArchiTech Studio — Жоспарлауларға экспресс-аудит",
        "hero_sub": "Жоспарларды жедел талдау және ҚР нормалары бойынша кеңес • ArchiTech командасы (АЖиОЗ 25-14)",
        "tabs": ["🏛️ Экспресс-аудит", "💬 ЖИ-ассистент", "📐 ҚР нормаларының анықтамалығы"],
        "params_title": "1. Параметрлер және сызба",
        "obj_label": "Нысан / үй-жай түрі",
        "obj_options": [
            "Пәтер / тұрғын бөлме",
            "Жеке / дара тұрғын үй",
            "Қоғамдық / оқу кеңістігі",
            "Кеңсе / коммерциялық үй-жай",
        ],
        "focus_label": "Тексеру фокусы",
        "focus_options": [
            "Кешенді аудит (эргономика + нормалар + аймақтарға бөлу)",
            "Өту жолдары, есіктер және қозғалыс қолжетімділігі",
            "Дымқыл аймақтар, асүй және инженерлік логика",
            "Жарық, инсоляция және функционалдық аймақтар",
        ],
        "upload_label": "Жоспарды немесе эскизді жүктеңіз (PNG, JPG)",
        "img_caption": "Дайындалған жоспар",
        "m_size": "Өлшемі",
        "m_light": "Жарық",
        "m_contrast": "Контраст",
        "warnings_prefix": "Сурет ерекшеліктері: ",
        "btn_pending": "⏳ Талдау басталды...",
        "btn_done": "✅ Аудит орындалды",
        "btn_run": "🚀 Жоспарлау талдауын іске қосу",
        "no_image_err": "Алдымен жоспарлау суретін жүктеңіз.",
        "report_title": "2. ЖИ сараптамалық қорытындысы",
        "spinner_audit": "Жоспарлауды талдап жатырмыз...",
        "badge_fmt": "Модель: {model} • Кілт #{key}",
        "download_btn": "📥 Есепті жүктеу (.txt)",
        "empty_audit": "Сол жақтан сызбаны жүктеп, «Жоспарлау талдауын іске қосу» батырмасын басыңыз.",
        "chat_title": "💬 Сәулетшінің ЖИ-ассистенті",
        "chat_attach_base": "Аудиттегі ағымдағы жоспарды чат сұрақтарына тіркеу",
        "chat_upload": "Чатқа қосымша фото/сызба (міндетті емес)",
        "chat_placeholder": "ҚР нормалары немесе жоспарлау бойынша сұрақ қойыңыз...",
        "spinner_chat": "Жауап дайындап жатырмыз...",
        "norms_title": "📐 Эргономика және ҚР нормаларының бағдарлары (СНиП / ҚНжЕ / ҚР ЕЖ)",
        "col_element": "Элемент",
        "col_norm": "Бағдар",
        "norms_rows": [
            {"Элемент": "Кіреберіс", "Ориентир": "1400–1500 мм"},
            {"Элемент": "Дәліз", "Ориентир": "1000–1200 мм"},
            {"Элемент": "Бөлмеаралық есік", "Ориентир": "800–900 мм"},
            {"Элемент": "Санитарлық торап есігі (сыртқа)", "Ориентир": "600–700 мм"},
            {"Элемент": "Баспалдақ маршы", "Ориентир": "900–1000 мм"},
        ],
        "prompt_lang": "казахском",
        "err_no_keys": "GEMINI_API_KEY (немесе GEMINI_API_KEY_2 / GEMINI_API_KEY_3) көрсетілмеген.",
        "err_empty": "Модель бос жауап қайтарды.",
        "err_quota": "Барлық қолжетімді API-кілттер бойынша сұрау лимиті (429) таусылды.",
        "err_503": "503 UNAVAILABLE — модель уақытша шамадан тыс жүктелген ({err}).",
        "err_req": "ЖИ сұрау қатесі: {err}",
    },
}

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


def prepare_image(uploaded_file, max_side: int = 640) -> tuple[Image.Image, dict, str]:
    raw_bytes = uploaded_file.getvalue()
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


def ask_ai(contents: list, temp: float = 0.25, t: dict | None = None) -> tuple[str, int, str]:
    t = t or TEXTS[st.session_state.get("lang", "RU")]
    keys = get_api_keys()
    if not keys:
        raise RuntimeError(t["err_no_keys"])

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
                    raise RuntimeError(t["err_empty"])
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
                    raise RuntimeError(t["err_req"].format(err=exc)) from exc

        if quota_hit and len(keys) > 1:
            continue
        if not overload_hit:
            break

    if quota_hit:
        raise RuntimeError(t["err_quota"])
    if overload_hit:
        raise RuntimeError(t["err_503"].format(err=type(last_err).__name__))
    raise RuntimeError(t["err_req"].format(err=last_err))


def set_lang(new_lang: str):
    st.session_state["lang"] = new_lang


def lock_and_queue_audit():
    t = TEXTS[st.session_state.get("lang", "RU")]
    if st.session_state.get("current_image") is None:
        st.session_state["audit_error"] = t["no_image_err"]
        return
    st.session_state["audit_error"] = ""
    st.session_state["audit_completed"] = True
    st.session_state["pending_audit"] = True


# ==========================================
# ИНИЦИАЛИЗАЦИЯ СОСТОЯНИЯ
# ==========================================
st.session_state.setdefault("lang", "RU")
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
    lang = st.session_state["lang"]
    t = TEXTS[lang]

    st.markdown("### 🏛️ ArchiTech Studio")
    st.caption(t["page_caption"])

    st.markdown(f"**{t['lang_label']}**")
    l_col1, l_col2 = st.columns(2)
    with l_col1:
        st.button(
            "🇷🇺 RU",
            key="lang_btn_ru",
            type="primary" if lang == "RU" else "secondary",
            on_click=set_lang,
            args=("RU",),
            use_container_width=True,
        )
    with l_col2:
        st.button(
            "🇰🇿 KZ",
            key="lang_btn_kz",
            type="primary" if lang == "KZ" else "secondary",
            on_click=set_lang,
            args=("KZ",),
            use_container_width=True,
        )

    lang = st.session_state["lang"]
    t = TEXTS[lang]

    keys_count = len(get_api_keys())
    active_num = (st.session_state["active_key_idx"] % max(keys_count, 1)) + 1 if keys_count else 0

    if keys_count:
        st.success(t["keys_ok"].format(count=keys_count, num=active_num))
    else:
        st.warning(t["keys_missing"])

    if st.button(t["clear_btn"], key="clear_state_btn", use_container_width=True):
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
    f"""
    <div class="hero-card">
        <div class="hero-badge">{t["hero_badge"]}</div>
        <h1>{t["hero_title"]}</h1>
        <p>{t["hero_sub"]}</p>
    </div>
    """,
    unsafe_allow_html=True,
)

tab_audit, tab_chat, tab_norms = st.tabs(t["tabs"])


# ==========================================
# ВКЛАДКА 1: ЭКСПРЕСС-АУДИТ
# ==========================================
with tab_audit:
    col_left, col_right = st.columns([1, 1.35], gap="large")

    with col_left:
        st.markdown('<div class="result-card">', unsafe_allow_html=True)
        st.subheader(t["params_title"])

        object_type = st.selectbox(t["obj_label"], t["obj_options"], key=f"obj_{lang}")
        focus_area = st.selectbox(t["focus_label"], t["focus_options"], key=f"focus_{lang}")
        uploaded = st.file_uploader(t["upload_label"], type=["png", "jpg", "jpeg"])

        if uploaded is not None:
            img_obj, meta, file_hash = prepare_image(uploaded, max_side=640)
            if file_hash != st.session_state["current_hash"]:
                st.session_state["current_image"] = img_obj
                st.session_state["current_hash"] = file_hash
                st.session_state["audit_meta"] = meta
                st.session_state["audit_report"] = ""
                st.session_state["audit_badge"] = ""
                st.session_state["audit_error"] = ""
                st.session_state["audit_completed"] = False
                st.session_state["pending_audit"] = False

            st.image(st.session_state["current_image"], caption=t["img_caption"], use_container_width=True)

            m1, m2, m3 = st.columns(3)
            m1.metric(t["m_size"], f"{meta['width']}×{meta['height']}")
            m2.metric(t["m_light"], f"{meta['brightness']}/255")
            m3.metric(t["m_contrast"], f"{meta['contrast']}")

            if meta["warnings"]:
                st.caption(t["warnings_prefix"] + ", ".join(meta["warnings"]))

        is_locked = bool(st.session_state.get("audit_completed", False)) or bool(
            st.session_state.get("pending_audit", False)
        )
        if st.session_state.get("pending_audit", False):
            btn_label = t["btn_pending"]
        elif st.session_state.get("audit_completed", False):
            btn_label = t["btn_done"]
        else:
            btn_label = t["btn_run"]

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
        st.subheader(t["report_title"])

        if st.session_state.get("audit_error"):
            st.error(st.session_state["audit_error"])

        if st.session_state.get("pending_audit", False):
            prompt = f"""Ты — старший архитектор-эксперт и консультант по строительным нормам и правилам Республики Казахстан (СНиП РК, ҚНжЕ, ҚР ЕЖ), специализирующийся на анализе планировочных решений, эргономике, функциональном зонировании и сценариях повседневного использования пространства.
Язык ответа: {t["prompt_lang"]}.
Тип объекта / помещения: {object_type}.
Фокус проверки: {focus_area}.

Проведи подробный, но структурный и не затянутый разбор приложенного чертежа, эскиза или планировки. Опирайся только на то, что реально видно на изображении и указано в параметрах.

Сформируй ответ в 4 чётких разделах:
1. Что изображено на плане и общая логика пространства: опиши зоны, помещения, перегородки, проёмы, мебель, потоки движения и зонирование (приватные, общие и хозяйственно-технические зоны).
2. Потенциальные ошибки, узкие места и вопросы к нормам РК (СНиП / ҚНжЕ / ҚР ЕЖ): укажи эргономические риски, узкие проходы, конфликт открывания дверей, доступ к санузлу/кухне, мокрые и инженерные зоны, освещённость/инсоляцию и безопасность/эвакуацию.
3. Конкретные рекомендации по улучшению: дай практичные архитектурно-планировочные решения по перераспределению зон, эргономике, проходам и выдели приоритетные шаги.
4. Каких данных и размеров не хватает для точной проверки: перечисли недостающие размеры в мм/см, площади, отметки высот, расположение стояков/вентиляции/несущих конструкций и стороны света.

Жёсткие правила: не выдумывай точные размеры, площади, расстояния и градусы, если они не подписаны на плане; если элемент на чертеже неразборчив или спорный — прямо напиши об этом вместо догадок; пиши по делу, без лишней воды и пустых вступлений."""
            with st.spinner(t["spinner_audit"]):
                try:
                    report, key_num, model_used = ask_ai(
                        [prompt, st.session_state["current_image"]], temp=0.25, t=t
                    )
                    st.session_state["audit_report"] = report
                    st.session_state["audit_badge"] = t["badge_fmt"].format(model=model_used, key=key_num)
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
                t["download_btn"],
                data=st.session_state["audit_report"],
                file_name=f"audit_report_{stamp}.txt",
                mime="text/plain",
                key="download_report_btn",
            )
        elif not st.session_state.get("audit_error"):
            st.info(t["empty_audit"])

        st.markdown("</div>", unsafe_allow_html=True)


# ==========================================
# ВКЛАДКА 2: ИИ-АССИСТЕНТ
# ==========================================
with tab_chat:
    st.markdown('<div class="result-card">', unsafe_allow_html=True)
    st.subheader(t["chat_title"])

    for m in st.session_state["chat_messages"]:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])

    send_base_img = st.checkbox(t["chat_attach_base"], value=False)
    chat_img_file = st.file_uploader(
        t["chat_upload"],
        type=["png", "jpg", "jpeg"],
        key="chat_uploader",
    )
    if chat_img_file is not None:
        c_img, _, _ = prepare_image(chat_img_file, max_side=640)
        st.session_state["chat_attached_img"] = c_img

    user_msg = st.chat_input(t["chat_placeholder"])
    if user_msg:
        st.session_state["chat_messages"].append({"role": "user", "content": user_msg})
        with st.chat_message("user"):
            st.markdown(user_msg)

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
Язык ответа: {t["prompt_lang"]}.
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
            with st.spinner(t["spinner_chat"]):
                try:
                    reply, key_num, model_used = ask_ai(payload, temp=0.4, t=t)
                    st.markdown(reply)
                    st.caption(t["badge_fmt"].format(model=model_used, key=key_num))
                    st.session_state["chat_messages"].append({"role": "assistant", "content": reply})
                except Exception as exc:
                    st.error(str(exc))

    st.markdown("</div>", unsafe_allow_html=True)


# ==========================================
# ВКЛАДКА 3: ШПАРГАЛКА НОРМ РК
# ==========================================
with tab_norms:
    st.markdown('<div class="result-card">', unsafe_allow_html=True)
    st.subheader(t["norms_title"])
    st.table(
        [
            {t["col_element"]: row["Элемент"], t["col_norm"]: row["Ориентир"]}
            for row in t["norms_rows"]
        ]
    )
    st.markdown("</div>", unsafe_allow_html=True)
