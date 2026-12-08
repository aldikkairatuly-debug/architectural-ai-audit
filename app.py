import hashlib
import io
import os
import streamlit as st
from google import genai
from google.genai import types
from PIL import Image

MODEL = "gemini-3.8-flash"

st.set_page_config(
    page_title="Architectural AI Audit | ArchiTech Studio",
    page_icon="🏛️",
    layout="wide",
)

api_key = st.secrets.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY")


@st.cache_resource
def get_client(key: str) -> genai.Client:
    return genai.Client(api_key=key)


def prep_img(img: Image.Image, max_px: int = 768) -> Image.Image:
    im = img.convert("RGB")
    if max(im.size) > max_px:
        im.thumbnail((max_px, max_px))
    return im


def ask_ai(contents: list, temp: float = 0.3) -> str:
    if not api_key:
        raise RuntimeError("Не найден GEMINI_API_KEY в Secrets.")
    client = get_client(api_key)
    resp = client.models.generate_content(
        model=MODEL,
        contents=contents,
        config=types.GenerateContentConfig(temperature=temp),
    )
    txt = (getattr(resp, "text", None) or "").strip()
    if not txt:
        raise RuntimeError("Модель вернула пустой ответ.")
    return txt


pw_hash = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()

st.session_state.setdefault("users", {"student": pw_hash("arch2026"), "guest_acc": pw_hash("1234")})
st.session_state.setdefault("user", None)
st.session_state.setdefault("chat", [])
st.session_state.setdefault("busy", False)
st.session_state.setdefault("last_done", None)
st.session_state.setdefault("plan_img", None)
st.session_state.setdefault("plan_hash", None)
st.session_state.setdefault("report", "")

with st.sidebar:
    st.title("ArchiTech Studio")
    lang = st.radio("Язык / Тіл", ["Русский", "Қазақша"])
    if st.session_state["user"]:
        st.write(f"Пользователь: **{st.session_state['user']}**")
        if st.button("Выйти / Шығу", use_container_width=True):
            st.session_state["user"] = None
            st.rerun()
        page = st.radio(
            "Раздел / Бөлім",
            ["Аудит планировки", "ИИ-чат", "Нормы ҚНжЕ / ҚР ЕЖ"],
        )
    else:
        page = None

if not st.session_state["user"]:
    st.title("🏛️ Architectural AI Audit")
    tab1, tab2 = st.tabs(["Вход", "Регистрация"])
    with tab1:
        login_u = st.text_input("Логин", value="student")
        login_p = st.text_input("Пароль", type="password", value="arch2026")
        if st.button("Войти", type="primary"):
            if st.session_state["users"].get(login_u.strip()) == pw_hash(login_p):
                st.session_state["user"] = login_u.strip()
                st.rerun()
            else:
                st.error("Неверный логин или пароль.")
    with tab2:
        new_u = st.text_input("Новый логин")
        new_p = st.text_input("Новый пароль", type="password")
        if st.button("Создать аккаунт"):
            if new_u.strip() and new_p:
                st.session_state["users"][new_u.strip()] = pw_hash(new_p)
                st.session_state["user"] = new_u.strip()
                st.rerun()
            else:
                st.warning("Введите логин и пароль.")
    if st.button("Войти как гость"):
        st.session_state["user"] = "Гость"
        st.rerun()
    st.stop()

out_lang = "казахском" if lang == "Қазақша" else "русском"

if page == "Аудит планировки":
    st.title("🏛️ Экспресс-аудит планировки")
    left, right = st.columns([1, 1.3])

    with left:
        obj = st.selectbox("Тип объекта", ["Квартира", "Частный дом", "Общественное/учебное", "Офис"])
        uploaded = st.file_uploader("Загрузите чертёж или эскиз", type=["png", "jpg", "jpeg"])

        if uploaded is not None:
            raw = uploaded.getvalue()
            h = hashlib.md5(raw).hexdigest()
            if h != st.session_state["plan_hash"]:
                st.session_state["plan_hash"] = h
                st.session_state["plan_img"] = prep_img(Image.open(io.BytesIO(raw)), 768)
                st.session_state["last_done"] = None

        img = st.session_state["plan_img"]
        if img is not None:
            st.image(img, use_container_width=True)

        run_id = f"{st.session_state['plan_hash']}_{obj}_{lang}" if img is not None else None
        is_done = (run_id is not None) and (st.session_state["last_done"] == run_id) and bool(st.session_state["report"])
        disabled = (img is None) or st.session_state["busy"] or is_done

        if st.session_state["busy"]:
            label = "⏳ Проверяем..."
        elif is_done:
            label = "✅ Проверено"
        else:
            label = "🚀 Проверить чертёж"

        clicked = st.button(label, type="primary", disabled=disabled, use_container_width=True)

    with right:
        if clicked and img is not None and not st.session_state["busy"]:
            st.session_state["busy"] = True
            prompt = (
                f"Ты архитектор по нормам РК (СНиП, ҚНжЕ, ҚР ЕЖ). Отвечай строго на {out_lang} языке. "
                f"Объект: {obj}. Дай краткий разбор по пунктам: "
                "1) что на плане, 2) ошибки и нормы, 3) что улучшить, 4) чего не хватает. "
                "Размеры не выдумывай, если их нет на чертеже."
            )
            try:
                with st.spinner("Анализируем чертёж..."):
                    st.session_state["report"] = ask_ai([prompt, img], temp=0.25)
                st.session_state["last_done"] = run_id
            except Exception as e:
                st.error(f"Ошибка: {e}")
            finally:
                st.session_state["busy"] = False

        if st.session_state["report"]:
            st.markdown(st.session_state["report"])
            st.download_button(
                "Скачать отчёт (.txt)",
                st.session_state["report"].encode("utf-8"),
                file_name="audit_report.txt",
            )
        elif img is None:
            st.info("Загрузите изображение слева, чтобы начать проверку.")

elif page == "ИИ-чат":
    st.title("💬 ИИ-ассистент архитектора")

    c1, c2 = st.columns([3, 1])
    with c1:
        attach_plan = st.checkbox("Прикреплять текущий чертёж к вопросу", value=False)
    with c2:
        if st.button("Очистить чат", use_container_width=True):
            st.session_state["chat"] = []
            st.rerun()

    for item in st.session_state["chat"]:
        with st.chat_message(item["role"]):
            st.markdown(item["text"])

    q = st.chat_input("Задайте вопрос по планировке или нормам РК...")
    if q:
        st.session_state["chat"].append({"role": "user", "text": q})
        with st.chat_message("user"):
            st.markdown(q)

        history_txt = "\n".join(
            f"{m['role']}: {m['text'][:250]}" for m in st.session_state["chat"][-5:-1]
        )
        rep_txt = st.session_state["report"][:600] if st.session_state["report"] else ""
        sys_prompt = (
            f"Ты ИИ-ассистент архитектора (нормы РК: СНиП, ҚНжЕ, ҚР ЕЖ). "
            f"Отвечай кратко и по делу на {out_lang} языке.\n"
            f"Предыдущий аудит: {rep_txt}\n"
            f"История: {history_txt}\n"
            f"Вопрос: {q}"
        )
        payload = [sys_prompt]
        if attach_plan and st.session_state["plan_img"] is not None:
            payload.append(st.session_state["plan_img"])

        with st.chat_message("assistant"):
            try:
                with st.spinner("Думаю..."):
                    ans = ask_ai(payload, temp=0.4)
                st.markdown(ans)
                st.session_state["chat"].append({"role": "assistant", "text": ans})
            except Exception as e:
                st.error(f"Ошибка: {e}")

else:
    st.title("📐 Нормы ҚНжЕ / ҚР ЕЖ")
    if lang == "Қазақша":
        st.markdown(
            "| Элемент | Ұсынылатын минимум |\n"
            "| :--- | :--- |\n"
            "| Кіреберіс | **1400–1500 мм** |\n"
            "| Дәліз | **1000–1200 мм** |\n"
            "| Бөлме есігі | **800–900 мм** |\n"
            "| Санузел есігі (сыртқа) | **600–700 мм** |\n"
            "| Баспалдақ | **900–1000 мм** |"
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
