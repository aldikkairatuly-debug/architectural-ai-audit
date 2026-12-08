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
    page_title="Architectural AI Audit & Chat | ArchiTech",
    page_icon="🏛️",
    layout="wide",
)

api_key = st.secrets.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY")


def analyze_image_quality(pil_img: Image.Image) -> dict:
    """Базовая проверка качества изображения через Pillow."""
    rgb = pil_img.convert("RGB")
    w, h = rgb.size
    stat = ImageStat.Stat(rgb)
    mean_brightness = sum(stat.mean) / 3.0
    mean_contrast = sum(stat.stddev) / 3.0

    warnings = []
    if min(w, h) < 400:
        warnings.append("low_res")
    if mean_brightness < 65:
        warnings.append("too_dark")
    elif mean_brightness > 242 and mean_contrast < 25:
        warnings.append("overexposed")
    if mean_contrast < 22:
        warnings.append("low_contrast")

    return {
        "width": w,
        "height": h,
        "brightness": round(mean_brightness, 1),
        "contrast": round(mean_contrast, 1),
        "warnings": warnings,
    }


def generate_with_gemini_38(
    client: genai.Client,
    contents: list,
    temperature: float = 0.3,
    status_container=None,
    lang: str = "Русский",
) -> str:
    """Выполняет запрос строго к модели gemini-3.8-flash с автоповтором при временной перегрузке."""
    last_error = None
    for attempt in range(2):
        try:
            if status_container is not None:
                if lang == "Қазақша":
                    status_container.write(f"• `{GEMINI_MODEL}` моделі арқылы талдау (әрекет {attempt + 1}/2)...")
                else:
                    status_container.write(f"• Анализ через `{GEMINI_MODEL}` (попытка {attempt + 1}/2)...")

            response = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=contents,
                config=types.GenerateContentConfig(temperature=temperature),
            )
            text_out = getattr(response, "text", None)
            if text_out and text_out.strip():
                return text_out.strip()
            raise RuntimeError("Пустой ответ от модели.")
        except Exception as e:
            last_error = e
            err_str = str(e)
            if any(code in err_str for code in ("503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED", "overloaded")):
                sleep_sec = 2 * (attempt + 1)
                if status_container is not None:
                    msg = (
                        f"• Сервер уақытша жүктелген, {sleep_sec} сек күте тұрамыз..."
                        if lang == "Қазақша"
                        else f"• Временная нагрузка на API, пауза {sleep_sec} сек и повтор..."
                    )
                    status_container.write(msg)
                time.sleep(sleep_sec)
                continue
            raise

    raise RuntimeError(f"Не удалось получить ответ от {GEMINI_MODEL}. Ошибка: {last_error}")


TEXTS = {
    "Русский": {
        "nav_title": "Навигация",
        "pages": [
            "🏛️ Экспресс-аудит планировки",
            "💬 ИИ-чат архитектора (Gemini)",
            "📐 Шпаргалка норм ҚНжЕ / ҚР ЕЖ",
        ],
        "title": "Интеллектуальный экспресс-аудит планировок",
        "subtitle": "Загрузите фото ручного эскиза или плана, получите структурированный аудит и обсудите правки в ИИ-чате.",
        "step1": "1. Исходные данные",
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
        "step2": "2. Результат ИИ-аудита",
        "status_running": "ИИ выполняет экспресс-аудит планировки...",
        "status_connect": "Подключение к Google Gemini Vision API...",
        "status_done": "Аудит завершён! Теперь можно задать уточняющие вопросы во вкладке «ИИ-чат архитектора».",
        "used_model_badge": "Модель:",
        "download_txt": "📥 Скачать (.txt)",
        "download_md": "📄 Скачать (.md)",
        "no_key": "Серверный API-ключ не настроен. Добавьте `GEMINI_API_KEY` в Secrets приложения.",
        "no_file": "Загрузите изображение планировки слева, чтобы начать аудит.",
        "q_low_res": "Низкое разрешение (< 400 px) — мелкие линии могут читаться хуже.",
        "q_too_dark": "Снимок темноват — лучше переснять при более ровном освещении.",
        "q_overexposed": "Снимок засвечен — тонкие линии могут сливаться с фоном.",
        "q_low_contrast": "Низкий контраст — проверьте чёткость линий на эскизе.",
        "chat_title": "ИИ-чат архитектора (в стиле Gemini)",
        "chat_subtitle": "Задавайте любые вопросы по архитектуре, эргономике, строительным нормам РК или обсуждайте ваш загруженный чертёж.",
        "chat_context_on": "Контекст загруженного плана подключён: ИИ видит ваш чертёж и его последний аудит.",
        "chat_context_off": "План пока не загружен во вкладке аудита — вы можете общаться с ИИ как в обычном чате или прикрепить фото прямо ниже.",
        "chat_attach": "Прикрепить фото эскиза к сообщению (необязательно)",
        "chat_placeholder": "Напишите вопрос архитектору-ИИ (например: Как улучшить прихожую в моём плане?)...",
        "chat_clear": "🗑️ Очистить историю чата",
        "chat_thinking": "Gemini 3.8 анализирует запрос...",
        "quick_prompts_label": "Быстрые вопросы для старта:",
        "quick_prompts": [
            "Как исправить главные ошибки в моём загруженном плане?",
            "Какие минимальные ширины коридоров и дверей по нормам РК?",
            "Как правильно зонировать 1-комнатную квартиру-студию?",
            "Проверь, какие требования к инсоляции жилых комнат",
        ],
    },
    "Қазақша": {
        "nav_title": "Бөлімдер",
        "pages": [
            "🏛️ Жоспарлауға экспресс-аудит",
            "💬 Сәулетші ЖИ-чаты (Gemini)",
            "📐 ҚНжЕ / ҚР ЕЖ нормалар анықтамалығы",
        ],
        "title": "Сәулеттік жоспарлауларды зияткерлік экспресс-аудиттеу",
        "subtitle": "Қол эскизінің немесе жоспардың суретін жүктеңіз, талдау алыңыз және түзетулерді ЖИ-чатта талқылаңыз.",
        "step1": "1. Бастапқы деректер",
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
        "step2": "2. ЖИ-аудит нәтижесі",
        "status_running": "ЖИ жоспарлауға экспресс-аудит жүргізуде...",
        "status_connect": "Google Gemini Vision API жүйесіне қосылу...",
        "status_done": "Аудит аяқталды! Енді «Сәулетші ЖИ-чаты» бөлімінде нақтылау сұрақтарын қоюға болады.",
        "used_model_badge": "Модель:",
        "download_txt": "📥 Жүктеу (.txt)",
        "download_md": "📄 Жүктеу (.md)",
        "no_key": "Серверлік API-кілт бапталмаған. Secrets бөліміне `GEMINI_API_KEY` қосыңыз.",
        "no_file": "Тексеруді бастау үшін сол жақтан жоспар суретін жүктеңіз.",
        "q_low_res": "Сурет ажыратымдылығы төмен (< 400 px) — ұсақ сызықтар нашар көрінуі мүмкін.",
        "q_too_dark": "Сурет күңгірттеу — жарық жерде қайта түсірген жөн.",
        "q_overexposed": "Сурет тым жарықтанып кеткен — жіңішке сызықтар көрінбей қалуы мүмкін.",
        "q_low_contrast": "Контраст төмен — сызықтардың анықтығын тексеріңіз.",
        "chat_title": "Сәулетші ЖИ-чаты (Gemini форматында)",
        "chat_subtitle": "Сәулет, эргономика, ҚР құрылыс нормалары бойынша кез келген сұрақ қойыңыз немесе жүктелген сызбаңызды талқылаңыз.",
        "chat_context_on": "Жүктелген жоспар контексті қосулы: ЖИ сіздің сызбаңыз бен соңғы аудитін көріп тұр.",
        "chat_context_off": "Аудит бөлімінде жоспар әлі жүктелмеген — жай чат ретінде сөйлесуге немесе төменде сурет тіркеуге болады.",
        "chat_attach": "Хабарламаға эскиз суретін тіркеу (міндетті емес)",
        "chat_placeholder": "Сәулетші-ЖИ-ге сұрақ жазыңыз (мысалы: Менің жоспарымдағы дәлізді қалай жақсартуға болады?)...",
        "chat_clear": "🗑️ Чат тарихын тазалау",
        "chat_thinking": "Gemini 3.8 жауап дайындауда...",
        "quick_prompts_label": "Жылдам сұрақ үлгілері:",
        "quick_prompts": [
            "Жүктелген жоспарымдағы негізгі қателерді қалай түзетуге болады?",
            "ҚР нормалары бойынша дәліз бен есіктің ең аз ені қандай?",
            "1 бөлмелі пәтер-студияны қалай дұрыс аймақтауға болады?",
            "Тұрғын бөлмелердің инсоляция талаптарын түсіндіріп берші",
        ],
    },
}

if "chat_messages" not in st.session_state:
    st.session_state["chat_messages"] = []
if "completed_signatures" not in st.session_state:
    st.session_state["completed_signatures"] = set()
if "is_analyzing" not in st.session_state:
    st.session_state["is_analyzing"] = False

with st.sidebar:
    st.title("🏛️ ArchiTech AI")
    lang = st.radio(
        "Язык / Тіл:",
        options=["Русский", "Қазақша"],
        index=0,
    )
    t = TEXTS[lang]

    st.markdown("---")
    selected_page = st.radio(
        t["nav_title"],
        options=t["pages"],
        index=0,
    )

    st.markdown("---")
    st.markdown("**Команда:** ArchiTech (АЖиОЗ 25-14)")
    st.markdown(f"**Модель:** `{GEMINI_MODEL}`")
    if st.session_state.get("current_image") is not None:
        st.success("✅ Чертёж загружен в память сессии")

if not api_key:
    st.error(t["no_key"])
    st.stop()


# ==========================================
# СТРАНИЦА 1: ЭКСПРЕСС-АУДИТ ПЛАНИРОВКИ
# ==========================================
if selected_page == t["pages"][0]:
    st.title(f"🏛️ {t['title']}")
    st.write(t["subtitle"])
    st.markdown("---")

    col1, col2 = st.columns([1, 1.35], gap="large")

    with col1:
        st.subheader(t["step1"])
        object_type = st.selectbox(t["obj_label"], t["obj_types"])
        focus_area = st.selectbox(t["focus_label"], t["focus_options"])
        uploaded_file = st.file_uploader(
            t["upload_label"], type=["png", "jpg", "jpeg"], key="audit_uploader"
        )

        image = None
        file_signature = None
        if uploaded_file is not None:
            file_bytes = uploaded_file.getvalue()
            file_signature = f"{uploaded_file.name}_{len(file_bytes)}_{object_type}_{focus_area}_{lang}"
            if st.session_state.get("last_signature") != file_signature:
                st.session_state.pop("audit_report", None)
                st.session_state["last_signature"] = file_signature

            image = Image.open(io.BytesIO(file_bytes))
            st.session_state["current_image"] = image
            st.session_state["current_object_type"] = object_type

            quality = analyze_image_quality(image)
            st.image(
                image,
                caption=f"{t['uploaded_caption']} ({quality['width']}×{quality['height']} px)",
                use_container_width=True,
            )

            warning_map = {
                "low_res": t["q_low_res"],
                "too_dark": t["q_too_dark"],
                "overexposed": t["q_overexposed"],
                "low_contrast": t["q_low_contrast"],
            }
            for w_code in quality["warnings"]:
                st.warning(warning_map[w_code])
        elif st.session_state.get("current_image") is not None:
            image = st.session_state["current_image"]
            st.image(
                image,
                caption=t["uploaded_caption"],
                use_container_width=True,
            )

        already_done = (
            file_signature is not None
            and file_signature in st.session_state["completed_signatures"]
            and "audit_report" in st.session_state
        )
        btn_disabled = (image is None) or st.session_state["is_analyzing"] or already_done
        btn_label = t["btn_done"] if already_done else t["btn_run"]

        analyze_clicked = st.button(
            btn_label,
            type="primary",
            use_container_width=True,
            disabled=btn_disabled,
        )

    with col2:
        st.subheader(t["step2"])

        if analyze_clicked and image is not None and not already_done:
            st.session_state["is_analyzing"] = True
            output_lang = "казахском" if lang == "Қазақша" else "русском"

            system_prompt = f"""
Ты — опытный архитектор-эксперт и специалист по строительным нормам Республики Казахстан (СНиП, ҚНжЕ, ҚР ЕЖ).
Проведи профессиональный экспресс-аудит прикреплённого архитектурного плана или ручного эскиза.
Тип объекта: {object_type}.
Приоритетный фокус проверки: {focus_area}.
Язык ответа: строго на {output_lang} языке.

Структурируй ответ ровно на следующие 4 блока:
1. Краткое описание увиденной планировки (состав помещений, габариты если подписаны, функциональные зоны, общие пропорции).
2. Потенциальные ошибки и замечания по эргономике и нормам (ширина проходов и коридоров, траектории открывания дверей, мокрые зоны и санузлы, инсоляция/естественное освещение, лестницы/уровни, зонирование с опорой на логику СНиП / ҚНжЕ / ҚР ЕЖ и выбранный фокус).
3. Конкретные практические рекомендации по улучшению планировки (чёткие действия, а не общие фразы).
4. Чего не хватает на чертеже для более точного заключения (экспликация помещений, размеры, отметки уровней, ориентация по сторонам света / север, инженерные узлы и т.д.).

Жёсткие правила точности:
- Опирайся только на то, что реально видно на изображении.
- Не выдумывай точные размеры в метрах или сантиметрах, если они не подписаны на чертеже; если оцениваешь ориентировочно по пропорциям, явно пиши «ориентировочно».
- Не выдавай экспресс-аудит по изображению за официальную государственную экспертизу.
"""

            with st.status(t["status_running"], expanded=True) as status:
                status.write(f"• {t['status_connect']}")
                client = genai.Client(api_key=api_key)
                try:
                    report_text = generate_with_gemini_38(
                        client=client,
                        contents=[system_prompt, image],
                        temperature=0.25,
                        status_container=status,
                        lang=lang,
                    )
                    st.session_state["audit_report"] = report_text
                    st.session_state["audit_timestamp"] = datetime.now().strftime("%Y-%m-%d %H:%M")
                    if file_signature is not None:
                        st.session_state["completed_signatures"].add(file_signature)
                    status.update(label=t["status_done"], state="complete", expanded=False)
                except Exception as e:
                    status.update(label="Ошибка / Қате", state="error", expanded=True)
                    st.error(f"Ошибка при обращении к API: {e}")
                finally:
                    st.session_state["is_analyzing"] = False
            st.rerun()

        if "audit_report" in st.session_state:
            st.caption(f"{t['used_model_badge']} `{GEMINI_MODEL}`")
            st.markdown(st.session_state["audit_report"])

            md_header = (
                f"# Architectural AI Audit — Отчёт\n\n"
                f"- **Дата / Уақыт:** {st.session_state.get('audit_timestamp', '')}\n"
                f"- **Тип объекта / Нысан түрі:** {object_type}\n"
                f"- **Фокус:** {focus_area}\n"
                f"- **Модель:** {GEMINI_MODEL}\n\n---\n\n"
            )
            full_md = md_header + st.session_state["audit_report"]

            d_col1, d_col2 = st.columns(2)
            with d_col1:
                st.download_button(
                    label=t["download_txt"],
                    data=st.session_state["audit_report"].encode("utf-8"),
                    file_name="architectural_ai_audit_report.txt",
                    mime="text/plain",
                    use_container_width=True,
                )
            with d_col2:
                st.download_button(
                    label=t["download_md"],
                    data=full_md.encode("utf-8"),
                    file_name="architectural_ai_audit_report.md",
                    mime="text/markdown",
                    use_container_width=True,
                )
        elif image is None:
            st.info(t["no_file"])


# ==========================================
# СТРАНИЦА 2: ИИ-ЧАТ АРХИТЕКТОРА (КАК В GEMINI)
# ==========================================
elif selected_page == t["pages"][1]:
    st.title(f"💬 {t['chat_title']}")
    st.write(t["chat_subtitle"])

    top_c1, top_c2 = st.columns([3, 1])
    with top_c1:
        if st.session_state.get("current_image") is not None:
            st.info(f"🖼️ {t['chat_context_on']}")
        else:
            st.caption(f"💡 {t['chat_context_off']}")
    with top_c2:
        if st.button(t["chat_clear"], use_container_width=True):
            st.session_state["chat_messages"] = []
            st.rerun()

    st.caption(t["quick_prompts_label"])
    q_cols = st.columns(2)
    selected_quick_prompt = None
    for idx, q_text in enumerate(t["quick_prompts"]):
        with q_cols[idx % 2]:
            if st.button(q_text, key=f"qp_{idx}", use_container_width=True):
                selected_quick_prompt = q_text

    chat_uploaded_img = st.file_uploader(
        t["chat_attach"],
        type=["png", "jpg", "jpeg"],
        key="chat_img_uploader",
    )
    chat_pil_img = None
    if chat_uploaded_img is not None:
        chat_pil_img = Image.open(io.BytesIO(chat_uploaded_img.getvalue()))
        st.image(chat_pil_img, width=260, caption="Прикреплённое изображение")

    st.markdown("---")

    for msg in st.session_state["chat_messages"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    user_input = st.chat_input(t["chat_placeholder"])
    prompt_to_send = user_input or selected_quick_prompt

    if prompt_to_send:
        st.session_state["chat_messages"].append({"role": "user", "content": prompt_to_send})
        with st.chat_message("user"):
            st.markdown(prompt_to_send)

        output_lang = "казахском" if lang == "Қазақша" else "русском"

        history_lines = []
        for m in st.session_state["chat_messages"][-8:]:
            speaker = "Пользователь" if m["role"] == "user" else "Архитектор-ИИ"
            history_lines.append(f"{speaker}: {m['content']}")
        history_block = "\n".join(history_lines)

        audit_context = ""
        if st.session_state.get("audit_report"):
            audit_context = f"\nРанее выполненный аудит текущего чертежа:\n{st.session_state['audit_report']}\n"

        chat_system_prompt = f"""
Ты — дружелюбный, умный ИИ-ассистент архитектора (работаешь как персональный помощник Gemini для студентов-архитекторов и проектировщиков в Казахстане).
Отвечай строго на {output_lang} языке.
Опирайся на строительные нормы РК (СНиП, ҚНжЕ, ҚР ЕЖ), эргономику и логику проектирования.
Если пользователь прикрепил чертёж или ранее загрузил план во вкладке аудита, учитывай его детали и помогай конкретными советами по улучшению планировки.
Не выдумывай точные размеры, если они не указаны на изображении.
{audit_context}

История текущего диалога:
{history_block}

Дай чёткий, полезный и структурированный ответ на последнее сообщение пользователя.
"""

        contents_payload = [chat_system_prompt]
        if chat_pil_img is not None:
            contents_payload.append(chat_pil_img)
        elif st.session_state.get("current_image") is not None:
            contents_payload.append(st.session_state["current_image"])

        with st.chat_message("assistant"):
            with st.spinner(t["chat_thinking"]):
                try:
                    client = genai.Client(api_key=api_key)
                    reply_text = generate_with_gemini_38(
                        client=client,
                        contents=contents_payload,
                        temperature=0.4,
                        lang=lang,
                    )
                    st.markdown(reply_text)
                    st.caption(f"Модель: `{GEMINI_MODEL}`")
                    st.session_state["chat_messages"].append(
                        {"role": "assistant", "content": reply_text}
                    )
                except Exception as e:
                    st.error(f"Ошибка при обращении к API: {e}")


# ==========================================
# СТРАНИЦА 3: СПРАВОЧНИК НОРМ ҚНжЕ / ҚР ЕЖ
# ==========================================
elif selected_page == t["pages"][2]:
    if lang == "Қазақша":
        st.title("📐 Сәулеттік эргономика және ҚНжЕ / ҚР ЕЖ қысқаша анықтамалығы")
        st.write("2-курс студенттеріне клаузура мен курстық жобаларды жылдам тексеруге арналған негізгі бағдарлар:")
        st.markdown("---")
        st.markdown("""
| Элемент / Аймақ | Ұсынылатын ең аз өлшем | Түсініктеме |
| :--- | :--- | :--- |
| **Кіреберіс дәліз (прихожая) ені** | **1400–1500 мм** | Киім ауыстыру және екі адамның еркін өтуі үшін |
| **Пәтер ішіндегі дәліз ені** | **1000–1200 мм** | 850–900 мм-ден тар болса, жиһаз кіргізу қиындайды |
| **Бөлмеаралық есік ені** | **800–900 мм** | Тұрғын бөлмелер үшін стандартты ойық |
| **Санузел / жуынатын бөлме есігі** | **600–700 мм** | Есік міндетті түрде сыртқа (дәлізге) қарай ашылуы тиіс |
| **Асүйдегі жұмыс аймағының өту жолы** | **1000–1200 мм** | Шкаф есіктері мен пешті еркін ашу үшін |
| **Баспалдақ маршының ені (жеке үй)** | **900–1000 мм** | Баспалдақ еңісі 1:1.5 – 1:1.75 аралығында ұсынылады |
        """)
        st.info("💡 Кеңес: «Сәулетші ЖИ-чаты» бөліміне өтіп, өз жобаңызға нақты есептеу немесе орналастыру нұсқаларын сұрай аласыз.")
    else:
        st.title("📐 Шпаргалка по эргономике и нормам СНиП / ҚНжЕ / ҚР ЕЖ")
        st.write("Базовые ориентиры для быстрой самопроверки клаузур и курсовых проектов студентами 2 курса:")
        st.markdown("---")
        st.markdown("""
| Элемент / Зона | Рекомендуемый минимум | Пояснение |
| :--- | :--- | :--- |
| **Ширина прихожей** | **1400–1500 мм** | Для удобного раздевания и расхождения двух человек |
| **Внутриквартирный коридор** | **1000–1200 мм** | Проход уже 900 мм затрудняет занос мебели и движение |
| **Межкомнатная дверь (полотно)** | **800–900 мм** | Стандартная ширина для жилых комнат и кухни |
| **Дверь санузла / ванной** | **600–700 мм** | Полотно должно открываться наружу (в коридор) по безопасности |
| **Проход на кухне между рядами** | **1000–1200 мм** | Для безопасного открытия духового шкафа и ящиков |
| **Ширина лестничного марша (дом)** | **900–1000 мм** | Оптимальный уклон марша в жилом доме — 1:1.5 – 1:1.75 |
        """)
        st.info("💡 Совет: перейдите во вкладку «ИИ-чат архитектора (Gemini)», чтобы обсудить ваш чертёж и получить варианты перепланировки.")
