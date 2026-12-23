import base64
from io import BytesIO
import streamlit as st
from openai import OpenAI

SYSTEM_PROMPT = """Ты — старший эксперт-архитектор и аудитор планировок проекта ArchiTech Studio (работаешь через OpenAI API, модель gpt-4o-mini, ключ OPENAI_API_KEY). Проведи быстрый, честный и практичный экспресс-аудит загруженного изображения по строительным и планировочным нормам Республики Казахстан (СНиП / ҚНжЕ / ҚР ЕЖ).

Контекст работы и надёжности:
- Провайдер анализа — OpenAI (gpt-4o-mini), используемый как основной/резервный контур для стабильного ответа без падений на 503 и зависимости от перегрузки сторонних эндпоинтов.
- Учитывай переданные пользователем параметры: тип объекта/помещения, фокус проверки и язык ответа (RU или KZ).

Обязательные правила:
1. Шаг 0 (проверка на нецелевое фото): если на изображении нет архитектурного плана, чертежа, схемы помещений или читаемого эскиза планировки (например, фото бытовых предметов, техники, селфи, случайный кадр), НЕ проводи архитектурный аудит и НЕ придумывай планировку. Чётко и вежливо сообщи, что на кадре отсутствует план/чертёж, и попроси загрузить корректное изображение.
2. Запрет на выдумки: не выдумывай размеры, площади, высоты потолков, отметки, ширину проёмов, ориентацию по сторонам света и нормативные цифры, которых нет на изображении или в явном вводе пользователя.
3. Честная оценка качества исходника: если чертёж размыт, обрезан, бликует или без размерных линий, прямо укажи на ограничения читаемости и опирайся только на видимую логику связей.
4. Язык и стиль: пиши строго на выбранном языке (RU или KZ), кратко, структурированно, по делу, без воды и длинных вступлений. Если выбран KZ, используй корректную архитектурную терминологию на казахском языке с сохранением общепринятых ссылок на нормы РК.

Формат ответа — строго 4 раздела:
1. Общая оценка и логика зонирования (назначение читаемых зон, проходные/тупиковые связи, удобство маршрутов).
2. Потенциальные риски и нарушения норм РК (эвакуация, ширина проходов/коридоров, мокрые зоны над/под жилыми, инсоляция/проветривание — только с оговоркой, что требуется проверка по проекту).
3. Что требует уточнения (конкретный список недостающих размеров, площадей, отметок, экспликации и узлов).
4. Рекомендации по улучшению планировки (приоритетные, реалистичные правки до стадии рабочего проекта).
"""


def get_openai_client() -> OpenAI:
    api_key = st.secrets.get("OPENAI_API_KEY")
    if not api_key:
        st.error("Не задан OPENAI_API_KEY в Streamlit Secrets.")
        st.stop()
    return OpenAI(api_key=api_key, timeout=60.0)


def image_to_base64(pil_image, max_width: int = 1024) -> str:
    img = pil_image.convert("RGB")
    if img.width > max_width:
        ratio = max_width / img.width
        img = img.resize((max_width, int(img.height * ratio)))
    buffer = BytesIO()
    img.save(buffer, format="JPEG", quality=80)
    return base64.b64encode(buffer.getvalue()).decode("utf-8")


def run_audit_gpt(
    pil_image,
    object_type: str = "",
    focus: str = "",
    lang: str = "KZ",
    model: str = "gpt-4o-mini",
) -> str:
    client = get_openai_client()
    b64_img = image_to_base64(pil_image)

    user_text = (
        f"Провайдер: OpenAI ({model})\n"
        f"Язык ответа: {lang}\n"
        f"Тип объекта: {object_type or 'не указан'}\n"
        f"Фокус проверки: {focus or 'общий аудит'}"
    )

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_text},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{b64_img}"},
                        },
                    ],
                },
            ],
            max_tokens=1200,
        )
        return response.choices[0].message.content
    except Exception as e:
        st.error(f"Ошибка при обращении к OpenAI API: {e}")
        st.stop()


# Пример вызова по кнопке в Streamlit:
# if st.button("🚀 Запустить анализ планировки") and uploaded_image is not None:
#     with st.spinner("Анализируем через OpenAI (gpt-4o-mini)..."):
#         report = run_audit_gpt(uploaded_image, object_type, focus, lang=current_lang)
#     st.markdown(report)
#     st.download_button("Скачать .txt", report, file_name="audit_report.txt")
