import os
import time
import streamlit as st
from PIL import Image
from google import genai
from google.genai import types

MODELS_TO_TRY = [
    "gemini-3.5-flash-lite",
    "gemini-3.8-flash",
]

# Настройка страницы
st.set_page_config(
    page_title="Architectural AI Audit | ArchiTech",
    page_icon="🏛️",
    layout="wide",
)

# Получение серверного API-ключа без отображения в интерфейсе
api_key = st.secrets.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY")

# Выбор языка в боковой панели
with st.sidebar:
    st.header("Настройки / Баптаулар")
    lang = st.radio(
        "Язык интерфейса и отчёта / Тіл:",
        options=["Русский", "Қазақша"],
        index=0,
    )
    st.markdown("---")
    st.markdown("**Команда:** ArchiTech (АЖИОЗ 25-14)")
    st.markdown(f"**Основная модель:** `{MODELS_TO_TRY[0]}`")
    st.markdown(
        "**Назначение:** экспресс-проверка планировок и ручных эскизов по нормам СНиП / ҚНжЕ / ҚР ЕЖ."
    )

# Тексты интерфейса для двух языков
TEXTS = {
    "Русский": {
        "title": "Интеллектуальный экспресс-аудит планировок",
        "subtitle": "Загрузите изображение ручного эскиза или плана, выберите тип объекта и получите структурированный разбор по эргономике, зонированию и строительным нормам.",
        "step1": "1. Исходные данные",
        "obj_label": "Тип объекта / помещения:",
        "obj_types": [
            "Квартира / жилая комната",
            "Частный / индивидуальный жилой дом",
            "Общественное / учебное пространство",
            "Офис / коммерческое помещение",
        ],
        "upload_label": "Выберите изображение плана или эскиза (PNG, JPG, JPEG)",
        "uploaded_caption": "Загруженный план",
        "btn_run": "🚀 Запустить анализ планировки",
        "step2": "2. Результат ИИ-аудита",
        "status_running": "ИИ анализирует планировку...",
        "status_connect": "Подключение к Google Gemini Vision API...",
        "status_check": "Проверка геометрии, проходов и функциональных зон...",
        "status_done": "Анализ завершён!",
        "download_btn": "📥 Скачать отчёт (.txt)",
        "no_key": "Серверный API-ключ не настроен. Добавьте GEMINI_API_KEY в Secrets приложения.",
        "no_file": "Загрузите изображение планировки слева, чтобы начать аудит.",
    },
    "Қазақша": {
        "title": "Сәулеттік жоспарлауларды зияткерлік экспресс-аудиттеу",
        "subtitle": "Қол эскизінің немесе жоспардың суретін жүктеңіз, нысан түрін таңдаңыз және эргономика, аймақтау және құрылыс нормалары бойынша құрылымдалған талдау алыңыз.",
        "step1": "1. Бастапқы деректер",
        "obj_label": "Нысан / бөлме түрі:",
        "obj_types": [
            "Пәтер / тұрғын бөлме",
            "Жеке тұрғын үй",
            "Қоғамдық / оқу кеңістігі",
            "Кеңсе / коммерциялық үй-жай",
        ],
        "upload_label": "Жоспар немесе эскиз суретін таңдаңыз (PNG, JPG, JPEG)",
        "uploaded_caption": "Жүктелген жоспар",
        "btn_run": "🚀 Жоспарлауды талдауды бастау",
        "step2": "2. ЖИ-аудит нәтижесі",
        "status_running": "ЖИ жоспарлауды талдауда...",
        "status_connect": "Google Gemini Vision API жүйесіне қосылу...",
        "status_check": "Геометрияны, өту жолдарын және функционалдық аймақтарды тексеру...",
        "status_done": "Талдау аяқталды!",
        "download_btn": "📥 Есепті жүктеп алу (.txt)",
        "no_key": "Серверлік API-кілт бапталмаған. Қолданбаның Secrets бөліміне GEMINI_API_KEY қосыңыз.",
        "no_file": "Аудитті бастау үшін сол жақтан жоспар суретін жүктеңіз.",
    },
}

t = TEXTS[lang]

st.title(f"🏛️ {t['title']}")
st.write(t["subtitle"])
st.markdown("---")

if not api_key:
    st.error(t["no_key"])
    st.stop()

col1, col2 = st.columns([1, 1.3], gap="large")

with col1:
    st.subheader(t["step1"])
    object_type = st.selectbox(t["obj_label"], t["obj_types"])
    uploaded_file = st.file_uploader(
        t["upload_label"], type=["png", "jpg", "jpeg"]
    )

    image = None
    if uploaded_file is not None:
        image = Image.open(uploaded_file)
        w, h = image.size
        st.image(
            image,
            caption=f"{t['uploaded_caption']} ({w}×{h} px)",
            use_container_width=True,
        )

    analyze_clicked = st.button(
        t["btn_run"],
        type="primary",
        use_container_width=True,
        disabled=(uploaded_file is None),
    )

with col2:
    st.subheader(t["step2"])

    if analyze_clicked and image is not None:
        output_lang = "казахском" if lang == "Қазақша" else "русском"

        system_prompt = f"""
Ты — опытный архитектор-эксперт и специалист по строительным нормам Республики Казахстан (СНиП, ҚНжЕ, ҚР ЕЖ).
Проведи профессиональный экспресс-аудит прикреплённого архитектурного плана или ручного эскиза.
Тип объекта: {object_type}.
Язык ответа: строго на {output_lang} языке.

Структурируй ответ ровно на следующие блоки:
1. Краткое описание увиденной планировки (состав помещений, габариты если видны, функциональные зоны).
2. Потенциальные ошибки и нарушения норм / эргономики (ширина проходов, открывание дверей, мокрые зоны, инсоляция, лестницы, зонирование со ссылками на логику СНиП / ҚНжЕ / ҚР ЕЖ).
3. Конкретные рекомендации по улучшению планировки.
4. Чего не хватает на чертеже для окончательного заключения (экспликация, размеры, отметки высот, смежные этажи и т.д.).

Правила:
- Опирайся только на то, что реально видно на изображении.
- Не выдумывай точные размеры в метрах, если они не подписаны на чертеже; если оцениваешь ориентировочно, явно указывай это.
"""

        with st.status(t["status_running"], expanded=True) as status:
            st.write(f"• {t['status_connect']}")
            client = genai.Client(api_key=api_key)

            st.write(f"• {t['status_check']}")
            response = None
            last_error = None

            try:
                for model_id in MODELS_TO_TRY:
                    for attempt in range(2):
                        try:
                            response = client.models.generate_content(
                                model=model_id,
                                contents=[system_prompt, image],
                                config=types.GenerateContentConfig(
                                    temperature=0.3,
                                ),
                            )
                            break
                        except Exception as e:
                            last_error = e
                            err_str = str(e)
                            if "503" in err_str or "UNAVAILABLE" in err_str:
                                time.sleep(2)
                                continue
                            if "404" in err_str or "NOT_FOUND" in err_str:
                                break
                            raise
                    if response is not None:
                        break

                if response is None:
                    raise last_error

                report_text = response.text
                st.session_state["audit_report"] = report_text
                status.update(label=t["status_done"], state="complete", expanded=False)
            except Exception as e:
                status.update(label="Ошибка / Қате", state="error", expanded=True)
                st.error(f"Ошибка при обращении к API: {e}")

    if "audit_report" in st.session_state:
        st.markdown(st.session_state["audit_report"])
        st.download_button(
            label=t["download_btn"],
            data=st.session_state["audit_report"].encode("utf-8"),
            file_name="architectural_ai_audit_report.txt",
            mime="text/plain",
        )
    elif uploaded_file is None:
        st.info(t["no_file"])
