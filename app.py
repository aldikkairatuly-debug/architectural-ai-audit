import hashlib
import io
import os
import time
from datetime import datetime
from PIL import Image, ImageStat
import streamlit as st
from google import genai
from google.genai import types

GEMINI_MODEL = "gemini-3.8-flash"

st.set_page_config(
    page_title="Architectural AI Audit | ArchiTech",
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
}

if "users_db" not in st.session_state:
    st.session_state["users_db"] = DEFAULT_USERS.copy()
if "auth_user" not in st.session_state:
    st.session_state["auth_user"] = None
if "chat_messages" not in st.session_state:
    st.session_state["chat_messages"] = []
if "completed_signatures" not in st.session_state:
    st.session_state["completed_signatures"] = set()
if "is_analyzing" not in st.session_state:
    st.session_state["is_analyzing"] = False


def resize_for_ai(pil_img: Image.Image, max_side: int = 1024) -> Image.Image:
    img_copy = pil_img.convert("RGB")
    if max(img_copy.size) > max_side:
        img_copy.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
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


def generate_audit_report(
    client: genai.Client,
    contents: list,
    status_container=None,
    lang: str = "Русский",
) -> str:
    last_error = None
    for attempt in range(2):
        try:
            if status_container is not None:
                msg = (
                    f"• Сызбаны талдау (әрекет {attempt + 1}/2)..."
                    if lang == "Қазақша"
                    else f"• Анализ чертежа (попытка {attempt + 1}/2)..."
                )
                status_container.write(msg)
            resp = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=contents,
                config=types.GenerateContentConfig(temperature=0.25),
            )
            if getattr(resp, "text", None) and resp.text.strip():
                return resp.text.strip()
            raise RuntimeError("Пустой ответ от модели.")
        except Exception as e:
            last_error = e
            if any(c in str(e) for c in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "overloaded")):
                time.sleep(2 * (attempt + 1))
                continue
            raise
    raise RuntimeError(f"Ошибка ИИ: {last_error}")


def stream_chat_response(client: genai.Client, contents: list, max_retries: int = 3):
    last_error = None
    for attempt in range(max_retries):
        try:
            response_stream = client.models.generate_content_stream(
                model=GEMINI_MODEL,
                contents=contents,
                config=types.GenerateContentConfig(temperature=0.4),
            )
            yielded_any = False
            for chunk in response_stream:
                chunk_text = getattr(chunk, "text", None)
                if chunk_text:
                    yielded_any = True
                    yield chunk_text
            if yielded_any:
                return
            raise RuntimeError("Пустой поток ответа от модели.")
        except Exception as e:
            last_error = e
            err_str = str(e)
            if (
                any(
                    code in err_str
                    for code in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "overloaded")
                )
                and attempt < max_retries - 1
            ):
                time.sleep(1.5 * (attempt + 1))
                continue
            raise
    raise RuntimeError(f"Сервер временно перегружен: {last_error}")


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
        "btn_done": "✅ Анализ для этого чертежа выполнен",
        "step2": "2. Экспертное заключение ИИ",
        "status_running": "ИИ выполняет экспресс-аудит планировки...",
        "status_connect": "Подключение к системе ИИ-анализа...",
        "status_done": "Аудит завершён! Детали можно обсудить во вкладке «ИИ-ассистент архитектора».",
        "download_txt": "📥 Скачать (.txt)",
        "download_md": "📄 Скачать (.md)",
        "no_key": "Добавьте `GEMINI_API_KEY` в Secrets приложения.",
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
        "chat_context_on": "Отчёт последнего аудита подключён к диалогу.",
        "chat_use_image": "Прикреплять картинку чертежа к каждому вопросу",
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
        "btn_done": "✅ Бұл сызба бойынша талдау орындалды",
        "step2": "2. ЖИ сараптамалық қорытындысы",
        "status_running": "ЖИ жоспарлауға экспресс-аудит жүргізуде...",
        "status_connect": "ЖИ-талдау жүйесіне қосылу...",
        "status_done": "Аудит аяқталды! Толығырақ «Сәулетші ЖИ-ассистенті» бөлімінде талқылауға болады.",
        "download_txt": "📥 Жүктеу (.txt)",
        "download_md": "📄 Жүктеу (.md)",
        "no_key": "Secrets бөліміне `GEMINI_API_KEY` қосыңыз.",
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
        "chat_context_on": "Соңғы аудит есебі диалогқа қосылған.",
        "chat_use_image": "Әр сұрақпен бірге сызба суретін жіберу",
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

if not api_key:
    st.error(t["no_key"])
    st.stop()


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
            image = None
            file_signature = None
            if uploaded_file is not None:
                raw_bytes = uploaded_file.getvalue()
                file_signature = f"{uploaded_file.name}_{len(raw_bytes)}_{object_type}_{focus_area}_{lang}"
                if st.session_state.get("last_signature") != file_signature:
                    st.session_state.pop("audit_report", None)
                    st.session_state["last_signature"] = file_signature
                image = Image.open(io.BytesIO(raw_bytes))
                st.session_state["current_image"] = resize_for_ai(image, max_side=1024)
                q = analyze_image_quality(image)
                st.image(
                    image,
                    caption=f"{t['uploaded_caption']} ({q['width']}×{q['height']} px)",
                    use_container_width=True,
                )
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
            elif st.session_state.get("current_image") is not None:
                image = st.session_state["current_image"]
                st.image(image, caption=t["uploaded_caption"], use_container_width=True)

            already_done = (
                file_signature is not None
                and file_signature in st.session_state["completed_signatures"]
                and "audit_report" in st.session_state
            )
            analyze_clicked = st.button(
                t["btn_done"] if already_done else t["btn_run"],
                type="primary",
                use_container_width=True,
                disabled=(image is None) or st.session_state["is_analyzing"] or already_done,
            )

    with col2:
        with st.container(border=True):
            st.subheader(t["step2"])
            if analyze_clicked and image is not None and not already_done:
                st.session_state["is_analyzing"] = True
                out_lang = "казахском" if lang == "Қазақша" else "русском"
                prompt = (
                    f"Ты — эксперт-архитектор и специалист по нормам РК (СНиП, ҚНжЕ, ҚР ЕЖ). "
                    f"Проведи экспресс-аудит планировки. Тип объекта: {object_type}. Фокус: {focus_area}. "
                    f"Язык ответа: строго на {out_lang} языке.\n"
                    "Структура ответа строго из 4 блоков:\n"
                    "1. Краткое описание увиденной планировки.\n"
                    "2. Потенциальные ошибки и замечания по эргономике и нормам (СНиП / ҚНжЕ / ҚР ЕЖ).\n"
                    "3. Конкретные рекомендации по улучшению планировки.\n"
                    "4. Чего не хватает на чертеже для точного заключения.\n"
                    "Не выдумывай точные размеры, если они не подписаны на чертеже."
                )
                with st.status(t["status_running"], expanded=True) as status:
                    status.write(f"• {t['status_connect']}")
                    try:
                        client = genai.Client(api_key=api_key)
                        report = generate_audit_report(
                            client, [prompt, resize_for_ai(image, 1280)], status, lang
                        )
                        st.session_state["audit_report"] = report
                        st.session_state["audit_timestamp"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                        if file_signature is not None:
                            st.session_state["completed_signatures"].add(file_signature)
                        status.update(label=t["status_done"], state="complete", expanded=False)
                    except Exception as e:
                        status.update(label="Ошибка / Қате", state="error", expanded=True)
                        st.error(f"Ошибка: {e}")
                    finally:
                        st.session_state["is_analyzing"] = False
                st.rerun()

            if "audit_report" in st.session_state:
                st.markdown(st.session_state["audit_report"])
                st.markdown("---")
                md_doc = (
                    f"# Architectural AI Audit — Отчёт\n"
                    f"- **Пользователь:** {st.session_state['auth_user']['name']}\n"
                    f"- **Дата:** {st.session_state.get('audit_timestamp', '')}\n\n---\n\n"
                    f"{st.session_state['audit_report']}"
                )
                c_a, c_b = st.columns(2)
                c_a.download_button(
                    t["download_txt"],
                    st.session_state["audit_report"].encode("utf-8"),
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
                st.session_state.get("audit_report") is not None
                or st.session_state.get("current_image") is not None
            )
            if has_context:
                st.info(t["chat_context_on"])
            else:
                st.caption(t["chat_context_off"])
        with tc2:
            if st.button(t["chat_clear"], use_container_width=True):
                st.session_state["chat_messages"] = []
                st.rerun()

        send_base_img = False
        if st.session_state.get("current_image") is not None:
            send_base_img = st.checkbox(
                t["chat_use_image"],
                value=(st.session_state.get("audit_report") is None),
            )

        st.caption(t["quick_prompts_label"])
        q_cols = st.columns(2)
        quick_msg = None
        for i, q_txt in enumerate(t["quick_prompts"]):
            if q_cols[i % 2].button(q_txt, key=f"qp_{i}", use_container_width=True):
                quick_msg = q_txt

        chat_pil_img = None
        with st.expander(f"📎 {t['chat_attach']}", expanded=False):
            c_up = st.file_uploader(
                t["chat_attach"],
                type=["png", "jpg", "jpeg"],
                key="chat_img_up",
                label_visibility="collapsed",
            )
            if c_up is not None:
                chat_pil_img = resize_for_ai(Image.open(io.BytesIO(c_up.getvalue())), 1024)
                st.image(chat_pil_img, width=220)

    st.markdown("")
    for m in st.session_state["chat_messages"]:
        with st.chat_message(m["role"], avatar="🧑‍🎓" if m["role"] == "user" else "🏛️"):
            st.markdown(m["content"])

    typed_msg = st.chat_input(t["chat_placeholder"])
    msg_to_send = typed_msg or quick_msg
    if msg_to_send:
        st.session_state["chat_messages"].append({"role": "user", "content": msg_to_send})
        with st.chat_message("user", avatar="🧑‍🎓"):
            st.markdown(msg_to_send)

        out_lang = "казахском" if lang == "Қазақша" else "русском"
        hist = "\n".join(
            [
                f"{'Пользователь' if x['role'] == 'user' else 'Ассистент'}: {x['content']}"
                for x in st.session_state["chat_messages"][-6:]
            ]
        )
        aud_ctx = (
            f"\nОтчёт аудита:\n{st.session_state['audit_report']}\n"
            if st.session_state.get("audit_report")
            else ""
        )
        sys_chat = (
            f"Ты — быстрый ИИ-ассистент архитектора (нормы РК: СНиП, ҚНжЕ, ҚР ЕЖ). "
            f"Отвечай строго на {out_lang} языке, кратко и по делу.{aud_ctx}\n"
            f"История:\n{hist}\nВопрос: {msg_to_send}"
        )
        payload = [sys_chat]
        if chat_pil_img is not None:
            payload.append(chat_pil_img)
        elif send_base_img and st.session_state.get("current_image") is not None:
            payload.append(st.session_state["current_image"])

        with st.chat_message("assistant", avatar="🏛️"):
            try:
                client = genai.Client(api_key=api_key)
                ans = st.write_stream(stream_chat_response(client, payload))
                st.session_state["chat_messages"].append({"role": "assistant", "content": ans})
            except Exception as e:
                st.error(f"Ошибка: {e}")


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
