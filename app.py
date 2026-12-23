import base64
from io import BytesIO
import streamlit as st
from openai import OpenAI

SYSTEM_PROMPT = """Ты — эксперт-архитектор проекта ArchiTech Studio.
Проведи экспресс-аудит планировки по нормам РК (СНиП / ҚНжЕ / ҚР ЕЖ).
Правила:
- Не выдумывай размеры и цифры, которых нет на изображении.
- Отвечай кратко, по делу, на выбранном языке (RU или KZ).
- Структурируй ответ ровно в 4 раздела:
  1. Общая оценка и логика зонирования
  2. Потенциальные риски и нарушения норм РК
  3. Что требует уточнения (размеры, площади, отметки)
  4. Рекомендации по улучшению планировки
"""


def get_openai_client() -> OpenAI:
    api_key = st.secrets.get("OPENAI_API_KEY")
    if not api_key:
        st.error("Не задан OPENAI_API_KEY в Streamlit Secrets.")
        st.stop()
    return OpenAI(api_key=api_key)


def image_to_base64(pil_image, max_width: int = 1280) -> str:
    img = pil_image.convert("RGB")
    if img.width > max_width:
        ratio = max_width / img.width
        img = img.resize((max_width, int(img.height * ratio)))
    buffer = BytesIO()
    img.save(buffer, format="JPEG", quality=85)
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
        f"Язык ответа: {lang}\n"
        f"Тип объекта: {object_type or 'не указан'}\n"
        f"Фокус проверки: {focus or 'общий аудит'}"
    )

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
        max_tokens=1500,
    )
    return response.choices[0].message.content


# Пример вызова по кнопке в Streamlit:
# if st.button("🚀 Запустить анализ планировки") and uploaded_image is not None:
#     with st.spinner("Анализируем через OpenAI..."):
#         report = run_audit_gpt(uploaded_image, object_type, focus, lang=current_lang)
#     st.markdown(report)
#     st.download_button("Скачать .txt", report, file_name="audit_report.txt")
