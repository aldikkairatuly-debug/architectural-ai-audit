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
FALLBACK_MODELS = ("gemini-2.5-flash",)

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


def get_api_keys() -> list[str]:
    found: list[str] = []
    for key_name in ("GEMINI_API_KEY", "GEMINI_API_KEY_2", "GEMINI_API_KEY_3"):
        val = None
        try:
            if hasattr(st, "secrets") and key_name in st.secrets:
                val = st.secrets[key_name]
        except Exception:
            val = None
        if not val:
            val = os.getenv(key_name)
        if val:
            cleaned = str(val).strip()
            if cleaned and cleaned not in found:
                found.append(cleaned)
    return found


API_KEYS = get_api_keys()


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

st.session_state.setdefault("users_db", {k: v.copy() for k, v in DEFAULT_USERS.items()})
st.session_state.setdefault("auth_user", None)
st.session_state.setdefault("chat_messages", [])
st.session_state.setdefault("chat_attached_img", None)
st.session_state.setdefault("reports_cache", {})
st.session_state.setdefault("running", False)
st.session_state.setdefault("btn_locked", False)
st.session_state.setdefault("active_key", None)
st.session_state.setdefault("current_image", None)
st.session_state.setdefault("plan_sig", None)
st.session_state.setdefault("plan_meta", None)
st.session_state.setdefault("audit_report", "")
st.session_state.setdefault("audit_timestamp", "")
st.session_state.setdefault("last_key_used", 0)
st.session_state.setdefault("last_model_used", MODEL)


@st.cache_resource
def get_client(key: str) -> genai.Client:
    return genai.Client(api_key=key)


@st.cache_data(show_spinner=False)
def process_uploaded_bytes(raw_bytes: bytes, max_side: int = 768) -> tuple[Image.Image, dict]:
    pil_img = Image.open(io.BytesIO(raw_bytes))
    rgb = pil_img.convert("RGB")
    w, h = rgb.size
    stat = ImageStat.Stat(rgb)
    brightness = round(sum(stat.mean) / 3.0, 1)
    contrast = round(sum(stat.stddev) / 3.0, 1)

    warnings = []
    if min(w, h) < 400:
        warnings.append("low_res")
    if brightness < 65:
        warnings.append("too_dark")
    elif brightness > 242 and contrast < 25:
        warnings.append("overexposed")
    if contrast < 22:
        warnings.append("low_contrast")

    resized = rgb.copy()
    if max(resized.size) > max_side:
        resized.thumbnail((max_side, max_side), Image.Resampling.BILINEAR)

    buf = io.BytesIO()
    resized.save(buf, format="JPEG", quality=85, optimize=True)
    jpeg_img = Image.open(io.BytesIO(buf.getvalue()))
    jpeg_img.load()

    meta = {
        "width": w,
        "height": h,
        "brightness": brightness,
        "contrast": contrast,
        "warnings": warnings,
    }
    return jpeg_img, meta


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


def ask_ai(contents: list, temp: float = 0.25, allow_model_fallback: bool = True) -> str:
    if not API_KEYS:
        raise RuntimeError("Добавьте GEMINI_API_KEY в Secrets приложения.")

    models_to_try = [MODEL]
    if allow_model_fallback:
        for fm in FALLBACK_MODELS:
            if fm not in models_to_try:
                models_to_try.append(fm)

    last_err: Exception | None = None
    quota_hit = False
    overload_hit = False

    # Начинаем со стартового ключа, сохраняя порядок всех доступных ключей
    start_idx = st.session_state.get("last_key_used", 0)
    if start_idx < 1 or start_idx > len(API_KEYS):
        start_idx = 0
    else:
        start_idx = start_idx - 1

    ordered_keys = API_KEYS[start_idx:] + API_KEYS[:start_idx]

    for current_model in models_to_try:
        for offset, key in enumerate(ordered_keys):
            real_key_num = ((start_idx + offset) % len(API_KEYS)) + 1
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
                        st.session_state["last_key_used"] = real_key_num
                        st.session_state["last_model_used"] = current_model
                        return text
                    raise RuntimeError("Модель вернула пустой ответ.")
                except Exception as e:
                    last_err = e
                    if _is_quota_error(e):
                        quota_hit = True
                        # Переключаемся на следующий API-ключ
                        break
                    if _is_retryable_error(e):
                        overload_hit = True
                        if attempt == 0:
                            time.sleep(1.5)
                            continue
                        # После повтора пробуем следующий ключ или модель
                        break
                    raise RuntimeError(f"Ошибка запроса к ИИ: {e}")

    if quota_hit:
        raise RuntimeError(
            "Исчерпан лимит запросов (429 RESOURCE_EXHAUSTED) по доступным ключам. "
            "Добавьте резервный ключ с другого аккаунта в .streamlit/secrets.toml или повторите позже."
        )
    if overload_hit:
        raise RuntimeError(
            f"503 UNAVAILABLE — модель временно перегружена ({type(last_err).__name__}). "
            "Подождите 1–2 минуты и повторите запрос."
        )
    raise RuntimeError(f"Ошибка запроса к ИИ: {last_err}")


TEXTS = {
    "Русский": {
        "nav_title": "Разделы платформы",
        "badge": "ARCHITECTURAL AI STUDIO • СНиП / ҚНжЕ / ҚР ЕЖ",
        "pages": [
            "🏛️ Экспресс-аудит планировки",
            "💬 ИИ-ассистент архитектора",
            "📐 Шпаргалка норм ҚНжЕ / ҚР ЕЖ",
        ],
        "title": "Интеллектуальный экспресс-аудит планировок",
        "subtitle": "Загрузите фото эскиза или плана, получите структурированный аудит и обсудите правки с ИИ-ассистентом.",
        "step1": "1. Исходные данные чертежа",
        "obj_label": "Тип объекта / помещения:",
        "obj_types": [
            "Квартира / жилая комната",
            "Частный / индивидуальный жилой дом",
            "Общественное / учебное пространство",
            "Офис / коммерческое помещение",
        ],
        "focus_label": "Фокус проверки:",
        "focus_options": [
            "Комплексный аудит (эргономика + нормы + зонирование)",
            "Проходы, двери и доступность передвижения",
            "Мокрые зоны, кухня и инженерная логика",
            "Свет, инсоляция и функциональное зонирование",
        ],
        "upload_label": "Выберите изображение плана или эскиза (PNG, JPG, JPEG)",
        "uploaded_caption": "Загруженный план",
        "btn_run": "🚀 Запустить анализ планировки",
        "btn_running": "⏳ Выполняется анализ...",
        "btn_done": "✅ Анализ для этого чертежа выполнен",
        "step2": "2. Экспертное заключение ИИ",
        "spinner_audit": "ИИ анализирует планировку...",
        "download_txt": "📥 Скачать (.txt)",
        "download_md": "📄 Скачать (.md)",
        "no_key": "Добавьте `GEMINI_API_KEY` в `.streamlit/secrets.toml` или Secrets приложения.",
        "no_file": "Загрузите изображение планировки слева, чтобы начать аудит.",
        "q_low_res": "Низкое разрешение (< 400 px).",
        "q_too_dark": "Снимок темноват — лучше переснять при лучшем освещении.",
        "q_overexposed": "Снимок засвечен.",
        "q_low_contrast": "Низкий контраст линий.",
        "metric_size": "Размер",
        "metric_light": "Свет",
        "metric_contrast": "Контраст",
        "chat_title": "ИИ-ассистент архитектора",
        "chat_subtitle": "Задавайте вопросы по архитектуре, нормам РК или обсуждайте загруженный чертёж.",
        "chat_context_on": "Контекст планировки или отчёта подключён к диалогу.",
        "chat_use_image": "Прикреплять картинку чертежа к вопросу",
        "chat_context_off": "План пока не загружен — можно общаться в чате или прикрепить фото ниже.",
        "chat_attach": "Прикрепить фото эскиза к сообщению",
        "chat_placeholder": "Напишите вопрос ИИ-ассистенту...",
        "chat_clear": "🗑️ Очистить чат",
        "quick_prompts_label": "Быстрые вопросы:",
        "quick_prompts": [
            "Как исправить главные ошибки в моём плане?",
            "Минимальные ширины коридоров и дверей по нормам РК?",
            "Как зонировать 1-комнатную квартиру-студию?",
            "Требования к инсоляции жилых комнат?",
        ],
        "auth_title": "Вход в платформу ArchiTech Studio",
        "auth_sub": "Войдите по аккаунту или откройте сервис в гостевом режиме в один клик.",
        "tab_login": "🔑 Вход",
        "tab_reg": "📝 Регистрация",
        "login_user": "Логин",
        "login_pass": "Пароль",
        "btn_login": "Войти",
        "btn_guest": "👤 Войти как гость (без регистрации)",
        "guest_hint": "Гостевой режим открывает полный доступ ко всем разделам.",
        "reg_name": "Имя или группа",
        "reg_user": "Логин",
        "reg_pass": "Пароль",
        "btn_reg": "Создать аккаунт",
        "logout_btn": "🚪 Выйти",
    },
    "Қазақша": {
        "nav_title": "Платформа бөлімдері",
        "badge": "ARCHITECTURAL AI STUDIO • ҚНжЕ / ҚР ЕЖ",
        "pages": [
            "🏛️ Жоспарлауға экспресс-аудит",
            "💬 Сәулетші ЖИ-ассистенті",
            "📐 ҚНжЕ / ҚР ЕЖ нормалар анықтамалығы",
        ],
        "title": "Сәулеттік жоспарлауларды зияткерлік экспресс-аудиттеу",
        "subtitle": "Эскиз немесе жоспар суретін жүктеңіз, аудит алыңыз және түзетулерді ЖИ-ассистентпен талқылаңыз.",
        "step1": "1. Сызбаның бастапқы деректері",
        "obj_label": "Нысан / бөлме түрі:",
        "obj_types": [
            "Пәтер / тұрғын бөлме",
            "Жеке тұрғын үй",
            "Қоғамдық / оқу кеңістігі",
            "Кеңсе / коммерциялық үй-жай",
        ],
        "focus_label": "Тексеру басымдығы:",
        "focus_options": [
            "Кешенді аудит (эргономика + нормалар + аймақтау)",
            "Өту жолдары, есіктер және қозғалыс ыңғайлылығы",
            "Ылғалды аймақтар, асүй және инженерлік логика",
            "Жарық, инсоляция және функционалдық аймақтау",
        ],
        "upload_label": "Жоспар немесе эскиз суретін таңдаңыз (PNG, JPG, JPEG)",
        "uploaded_caption": "Жүктелген жоспар",
        "btn_run": "🚀 Жоспарлауды талдауды бастау",
        "btn_running": "⏳ Талдау жүріп жатыр...",
        "btn_done": "✅ Бұл сызба бойынша талдау орындалды",
        "step2": "2. ЖИ сараптамалық қорытындысы",
        "spinner_audit": "ЖИ жоспарлауды талдап жатыр...",
        "download_txt": "📥 Жүктеу (.txt)",
        "download_md": "📄 Жүктеу (.md)",
        "no_key": "`.streamlit/secrets.toml` немесе Secrets бөліміне `GEMINI_API_KEY` қосыңыз.",
        "no_file": "Бастау үшін сол жақтан жоспар суретін жүктеңіз.",
        "q_low_res": "Ажыратымдылық төмен (< 400 px).",
        "q_too_dark": "Сурет күңгірттеу — жарық жерде қайта түсіріңіз.",
        "q_overexposed": "Сурет тым жарық.",
        "q_low_contrast": "Контраст төмен.",
        "metric_size": "Өлшем",
        "metric_light": "Жарық",
        "metric_contrast": "Контраст",
        "chat_title": "Сәулетші ЖИ-ассистенті",
        "chat_subtitle": "Сәулет, ҚР нормалары бойынша сұрақ қойыңыз немесе жүктелген сызбаны талқылаңыз.",
        "chat_context_on": "Жоспар немесе аудит есебі диалогқа қосылған.",
        "chat_use_image": "Сызба суретін сұраққа тіркеу",
        "chat_context_off": "Жоспар әлі жүктелмеген — еркін чатта сөйлесуге немесе фото тіркеуге болады.",
        "chat_attach": "Хабарламаға эскиз суретін тіркеу",
        "chat_placeholder": "ЖИ-ассистентке сұрақ жазыңыз...",
        "chat_clear": "🗑️ Тарихты тазалау",
        "quick_prompts_label": "Жылдам сұрақтар:",
        "quick_prompts": [
            "Жоспарымдағы негізгі қателерді қалай түзетуге болады?",
            "ҚР нормасы бойынша дәліз бен есіктің ең аз ені қандай?",
            "1 бөлмелі пәтер-студияны қалай аймақтау керек?",
            "Тұрғын бөлмелердің инсоляция талаптары қандай?",
        ],
        "auth_title": "ArchiTech Studio платформасына кіру",
        "auth_sub": "Аккаунтпен кіріңіз не бір батырмамен қонақ ретінде ашыңыз.",
        "tab_login": "🔑 Кіру",
        "tab_reg": "📝 Тіркелу",
        "login_user": "Логин",
        "login_pass": "Құпиясөз",
        "btn_login": "Кіру",
        "btn_guest": "👤 Қонақ ретінде кіру (тіркелусіз)",
        "guest_hint": "Қонақ режимі барлық бөлімдерге толық қолжетімділік береді.",
        "reg_name": "Аты-жөні немесе топ",
        "reg_user": "Логин",
        "reg_pass": "Құпиясөз",
        "btn_reg": "Аккаунт құру",
        "logout_btn": "🚪 Шығу",
    },
}

with st.sidebar:
    st.markdown("## 🏛️ ArchiTech Studio")
    lang = st.radio("Язык / Тіл:", options=["Русский", "Қазақша"], index=0)
    t = TEXTS[lang]
    if st.session_state["auth_user"] is not None:
        u = st.session_state["auth_user"]
        st.markdown("---")
        st.markdown(f"**👤 {u['name']}**")
        st.caption(u["role"])
        st.caption(f"API ключей загружено: {len(API_KEYS)}")
        if st.button(t["logout_btn"], use_container_width=True):
            st.session_state["auth_user"] = None
            st.rerun()
        st.markdown("---")
        selected_page = st.radio(t["nav_title"], options=t["pages"], index=0)
    else:
        selected_page = None
    st.markdown("---")
    st.markdown("**Команда:** ArchiTech (АЖиОЗ 25-14)")


def render_hero(title_text: str, subtitle_text: str):
    st.markdown(
        f'<div class="hero-card"><div class="hero-badge">{t["badge"]}</div>'
        f'<div class="hero-title">{title_text}</div><p class="hero-sub">{subtitle_text}</p></div>',
        unsafe_allow_html=True,
    )


# ==========================================
# ЭКРАН ВХОДА
# ==========================================
if st.session_state["auth_user"] is None:
    render_hero(f"🏛️ {t['auth_title']}", t["auth_sub"])
    _, center_col, _ = st.columns([1, 1.5, 1])
    with center_col:
        with st.container(border=True):
            tab_in, tab_up = st.tabs([t["tab_login"], t["tab_reg"]])
            with tab_in:
                with st.form("login_form"):
                    u_in = st.text_input(t["login_user"], placeholder="student")
                    p_in = st.text_input(t["login_pass"], type="password", placeholder="arch2026")
                    ok_login = st.form_submit_button(t["btn_login"], type="primary", use_container_width=True)
                if ok_login:
                    uc = u_in.strip().lower()
                    db = st.session_state["users_db"]
                    if uc in db and db[uc]["password_hash"] == hash_pw(p_in):
                        st.session_state["auth_user"] = {
                            "username": uc,
                            "name": db[uc]["name"],
                            "role": db[uc]["role"],
                            "is_guest": False,
                        }
                        st.rerun()
                    else:
                        st.error("Неверный логин или пароль. Демо: `student` / `arch2026`")
                with st.expander("ℹ️ Демо-аккаунты"):
                    st.markdown("- `student` / `arch2026`\n- `architech` / `admin2026`\n- `expert` / `expert2026`")
            with tab_up:
                with st.form("reg_form"):
                    rn = st.text_input(t["reg_name"])
                    ru = st.text_input(t["reg_user"])
                    rp = st.text_input(t["reg_pass"], type="password")
                    ok_reg = st.form_submit_button(t["btn_reg"], type="primary", use_container_width=True)
                if ok_reg:
                    un = ru.strip().lower()
                    if not un or not rp or not rn.strip():
                        st.warning("Заполните все поля.")
                    elif un in st.session_state["users_db"]:
                        st.error("Логин уже занят.")
                    else:
                        st.session_state["users_db"][un] = {
                            "name": rn.strip(),
                            "role": "Пользователь",
                            "password_hash": hash_pw(rp),
                        }
                        st.session_state["auth_user"] = {
                            "username": un,
                            "name": rn.strip(),
                            "role": "Пользователь",
                            "is_guest": False,
                        }
                        st.rerun()
            st.markdown("---")
            if st.button(t["btn_guest"], use_container_width=True):
                st.session_state["auth_user"] = {
                    "username": "guest",
                    "name": "Гость / Қонақ",
                    "role": "Гость",
                    "is_guest": True,
                }
                st.rerun()
            st.caption(t["guest_hint"])
    st.stop()

if not API_KEYS:
    st.error(t["no_key"])
    st.stop()

out_lang = "казахском" if lang == "Қазақша" else "русском"


# ==========================================
# СТРАНИЦА 1: ЭКСПРЕСС-АУДИТ
# ==========================================
if selected_page == t["pages"][0]:
    render_hero(f"🏛️ {t['title']}", t["subtitle"])
    col1, col2 = st.columns([1, 1.35], gap="large")
    with col1:
        with st.container(border=True):
            st.subheader(t["step1"])
            object_type = st.selectbox(t["obj_label"], t["obj_types"])
            focus_area = st.selectbox(t["focus_label"], t["focus_options"])
            uploaded_file = st.file_uploader(
                t["upload_label"], type=["png", "jpg", "jpeg"], key="audit_uploader"
            )

            img_sig = st.session_state.get("plan_sig")
            q = st.session_state.get("plan_meta")

            if uploaded_file is not None:
                raw_bytes = uploaded_file.getvalue()
                new_sig = hashlib.md5(raw_bytes).hexdigest()
                if new_sig != img_sig:
                    img_sig = new_sig
                    st.session_state["plan_sig"] = img_sig
                    processed_img, q = process_uploaded_bytes(raw_bytes, max_side=768)
                    st.session_state["current_image"] = processed_img
                    st.session_state["plan_meta"] = q
                    st.session_state["btn_locked"] = False

            image = st.session_state.get("current_image")
            if image is not None:
                cap = (
                    f"{t['uploaded_caption']} ({q['width']}×{q['height']} px)"
                    if q
                    else t["uploaded_caption"]
                )
                st.image(image, caption=cap, use_container_width=True)
                if q:
                    m1, m2, m3 = st.columns(3)
                    m1.metric(t["metric_size"], f"{q['width']}×{q['height']}")
                    m2.metric(t["metric_light"], f"{q['brightness']}/255")
                    m3.metric(t["metric_contrast"], f"{q['contrast']}")
                    w_map = {
                        "low_res": t["q_low_res"],
                        "too_dark": t["q_too_dark"],
                        "overexposed": t["q_overexposed"],
                        "low_contrast": t["q_low_contrast"],
                    }
                    for wc in q["warnings"]:
                        st.warning(w_map[wc])

            check_key = f"{img_sig}_{object_type}_{focus_area}_{lang}" if img_sig else None

            if check_key is not None and st.session_state["active_key"] not in (None, check_key):
                st.session_state["btn_locked"] = False

            cached_entry = (
                st.session_state["reports_cache"].get(check_key) if check_key else None
            )
            already_done = bool(cached_entry)

            is_disabled = (
                (image is None)
                or already_done
                or st.session_state["running"]
                or st.session_state["btn_locked"]
            )

            if already_done:
                btn_label = t["btn_done"]
            elif st.session_state["running"] or st.session_state["btn_locked"]:
                btn_label = t["btn_running"]
            else:
                btn_label = t["btn_run"]

            def _lock_btn():
                st.session_state["btn_locked"] = True
                st.session_state["active_key"] = check_key

            analyze_clicked = st.button(
                btn_label,
                type="primary",
                use_container_width=True,
                disabled=is_disabled,
                key="check_plan_btn",
                on_click=_lock_btn,
            )

    with col2:
        with st.container(border=True):
            st.subheader(t["step2"])
            if analyze_clicked and image is not None and not already_done and not st.session_state["running"]:
                st.session_state["running"] = True
                prompt = (
                    f"Эксперт-архитектор по нормам РК (СНиП, ҚНжЕ, ҚР ЕЖ). Язык: {out_lang}. "
                    f"Объект: {object_type}. Фокус: {focus_area}. "
                    "Кратко и по делу в 4 пунктах: 1) что на плане, 2) ошибки и нормы, 3) улучшения, 4) чего не хватает. "
                    "Размеры не выдумывай, если не подписаны."
                )
                try:
                    with st.spinner(t["spinner_audit"]):
                        report_text = ask_ai([prompt, image], temp=0.25)
                    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
                    st.session_state["audit_report"] = report_text
                    st.session_state["audit_timestamp"] = ts
                    if check_key is not None:
                        st.session_state["reports_cache"][check_key] = {
                            "text": report_text,
                            "ts": ts,
                        }
                except Exception as e:
                    st.session_state["btn_locked"] = False
                    st.error(str(e))
                finally:
                    st.session_state["running"] = False

            active_report = ""
            active_ts = st.session_state.get("audit_timestamp", "")
            if cached_entry:
                active_report = cached_entry["text"]
                active_ts = cached_entry["ts"]
                st.session_state["audit_report"] = active_report
                st.session_state["audit_timestamp"] = active_ts
            elif st.session_state.get("audit_report"):
                active_report = st.session_state["audit_report"]

            if active_report:
                st.markdown(active_report)
                st.markdown("---")
                md_doc = (
                    f"# Architectural AI Audit — Отчёт\n"
                    f"- **Пользователь:** {st.session_state['auth_user']['name']}\n"
                    f"- **Дата:** {active_ts}\n\n---\n\n"
                    f"{active_report}"
                )
                c_a, c_b = st.columns(2)
                c_a.download_button(
                    t["download_txt"],
                    active_report.encode("utf-8"),
                    "report.txt",
                    "text/plain",
                    use_container_width=True,
                )
                c_b.download_button(
                    t["download_md"],
                    md_doc.encode("utf-8"),
                    "report.md",
                    "text/markdown",
                    use_container_width=True,
                )
            elif image is None:
                st.info(t["no_file"])


# ==========================================
# СТРАНИЦА 2: ИИ-АССИСТЕНТ
# ==========================================
elif selected_page == t["pages"][1]:
    render_hero(f"💬 {t['chat_title']}", t["chat_subtitle"])
    with st.container(border=True):
        tc1, tc2 = st.columns([3.5, 1])
        with tc1:
            has_context = (
                bool(st.session_state.get("audit_report"))
                or st.session_state.get("current_image") is not None
                or st.session_state.get("chat_attached_img") is not None
            )
            if has_context:
                st.info(t["chat_context_on"])
            else:
                st.caption(t["chat_context_off"])
        with tc2:
            if st.button(t["chat_clear"], use_container_width=True):
                st.session_state["chat_messages"] = []
                st.session_state["chat_attached_img"] = None
                st.rerun()

        send_base_img = False
        if st.session_state.get("current_image") is not None:
            send_base_img = st.checkbox(t["chat_use_image"], value=False)

        st.caption(t["quick_prompts_label"])
        q_cols = st.columns(2)
        quick_msg = None
        for i, q_txt in enumerate(t["quick_prompts"]):
            if q_cols[i % 2].button(q_txt, key=f"qp_{i}", use_container_width=True):
                quick_msg = q_txt

        with st.expander(f"📎 {t['chat_attach']}", expanded=False):
            c_up = st.file_uploader(
                t["chat_attach"],
                type=["png", "jpg", "jpeg"],
                key="chat_img_up",
                label_visibility="collapsed",
            )
            if c_up is not None:
                try:
                    att_img, _ = process_uploaded_bytes(c_up.getvalue(), max_side=768)
                    st.session_state["chat_attached_img"] = att_img
                except Exception:
                    st.session_state["chat_attached_img"] = None
                    st.error("Не удалось открыть вложение. Загрузите файл PNG или JPG.")

            if st.session_state.get("chat_attached_img") is not None:
                st.image(st.session_state["chat_attached_img"], width=220)
                if st.button("✖ Убрать вложение", key="clear_chat_img"):
                    st.session_state["chat_attached_img"] = None
                    st.rerun()

    st.markdown("")
    for m in st.session_state["chat_messages"]:
        with st.chat_message(m["role"], avatar="🧑‍🎓" if m["role"] == "user" else "🏛️"):
            st.markdown(m["content"])

    typed_msg = st.chat_input(t["chat_placeholder"])
    msg_to_send = typed_msg or quick_msg
    if msg_to_send:
        prev_msgs = st.session_state["chat_messages"][-3:]
        st.session_state["chat_messages"].append({"role": "user", "content": msg_to_send})
        with st.chat_message("user", avatar="🧑‍🎓"):
            st.markdown(msg_to_send)

        hist = "\n".join(
            f"{'Пользователь' if x['role'] == 'user' else 'Ассистент'}: {x['content'][:250]}"
            for x in prev_msgs
        )
        aud_ctx = (
            f"\nОтчёт аудита:\n{st.session_state['audit_report'][:600]}\n"
            if st.session_state.get("audit_report")
            else ""
        )
        sys_chat = (
            f"ИИ-ассистент архитектора (нормы РК: СНиП, ҚНжЕ, ҚР ЕЖ). Язык: {out_lang}. Кратко и по делу.{aud_ctx}\n"
            f"Диалог:\n{hist}\nВопрос: {msg_to_send}"
        )
        payload = [sys_chat]
        if st.session_state.get("chat_attached_img") is not None:
            payload.append(st.session_state["chat_attached_img"])
        elif send_base_img and st.session_state.get("current_image") is not None:
            payload.append(st.session_state["current_image"])

        with st.chat_message("assistant", avatar="🏛️"):
            try:
                with st.spinner("..."):
                    ans = ask_ai(payload, temp=0.4)
                st.markdown(ans)
                st.session_state["chat_messages"].append({"role": "assistant", "content": ans})
            except Exception as e:
                st.error(str(e))


# ==========================================
# СТРАНИЦА 3: СПРАВОЧНИК НОРМ
# ==========================================
elif selected_page == t["pages"][2]:
    render_hero(
        "📐 ҚНжЕ / ҚР ЕЖ нормалар анықтамалығы" if lang == "Қазақша" else "📐 Шпаргалка норм СНиП / ҚНжЕ / ҚР ЕЖ",
        "2-курс студенттеріне арналған негізгі өлшемдер." if lang == "Қазақша" else "Базовые ориентиры для студентов 2 курса.",
    )
    with st.container(border=True):
        if lang == "Қазақша":
            st.markdown(
                "| Элемент | Ұсынылатын өлшем |\n"
                "| :--- | :--- |\n"
                "| Кіреберіс дәліз | **1400–1500 мм** |\n"
                "| Пәтер дәлізі | **1000–1200 мм** |\n"
                "| Бөлме есігі | **800–900 мм** |\n"
                "| Санузел есігі (сыртқа ашылады) | **600–700 мм** |\n"
                "| Баспалдақ маршы | **900–1000 мм** |"
            )
        else:
            st.markdown(
                "| Элемент | Рекомендуемый минимум |\n"
                "| :--- | :--- |\n"
                "| Прихожая | **1400–1500 мм** |\n"
                "| Коридор | **1000–1200 мм** |\n"
                "| Межкомнатная дверь | **800–900 мм** |\n"
                "| Дверь санузла (наружу) | **600–700 мм** |\n"
                "| Лестничный марш | **900–1000 мм** |"
            )
