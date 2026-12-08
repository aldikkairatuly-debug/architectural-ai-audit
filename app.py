import hashlib
import io
import os
import time
from PIL import Image
import streamlit as st
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

MODEL = "gemini-3.8-flash"
st.set_page_config(page_title="Architectural AI Audit", page_icon="🏛️", layout="wide")

api_key = st.secrets.get("GEMINI_API_KEY") or os.getenv("GEMINI_API_KEY")
if not api_key:
    st.error("Добавьте GEMINI_API_KEY в Secrets.")
    st.stop()


@st.cache_resource
def get_client(key: str) -> genai.Client:
    return genai.Client(api_key=key)


def fit_img(img: Image.Image, size: int = 900) -> Image.Image:
    im = img.convert("RGB")
    if max(im.size) > size:
        im.thumbnail((size, size), Image.Resampling.LANCZOS)
    return im


def _is_retryable(err: Exception) -> bool:
    if isinstance(err, genai_errors.ServerError):
        return True
    msg = str(err).upper()
    return any(x in msg for x in ("503", "429", "500", "502", "504", "UNAVAILABLE", "OVERLOADED"))


def ask_once(contents: list, temp: float = 0.3) -> str:
    client = get_client(api_key)
    last_err = None
    for attempt in range(3):
        try:
            r = client.models.generate_content(
                model=MODEL,
                contents=contents,
                config=types.GenerateContentConfig(temperature=temp),
            )
            if getattr(r, "text", None) and r.text.strip():
                return r.text.strip()
            raise RuntimeError("Пустой ответ от модели.")
        except Exception as e:
            last_err = e
            if _is_retryable(e) and attempt < 2:
                time.sleep(1.0 * (attempt + 1))
                continue
            break
    raise RuntimeError(f"Сервер временно перегружен ({type(last_err).__name__}). Повторите позже.")


def stream_reply(contents: list):
    client = get_client(api_key)
    last_err = None
    for attempt in range(3):
        try:
            got = False
            for ch in client.models.generate_content_stream(
                model=MODEL,
                contents=contents,
                config=types.GenerateContentConfig(temperature=0.4),
            ):
                if getattr(ch, "text", None):
                    got = True
                    yield ch.text
            if got:
                return
            raise RuntimeError("Пустой поток ответа.")
        except Exception as e:
            last_err = e
            if _is_retryable(e) and attempt < 2:
                time.sleep(1.0 * (attempt + 1))
                continue
            break
    raise RuntimeError(f"Сервер временно перегружен ({type(last_err).__name__}). Повторите позже.")


pw_hash = lambda p: hashlib.sha256(p.encode()).hexdigest()
st.session_state.setdefault("users", {"student": pw_hash("arch2026"), "guest_acc": pw_hash("1234")})
st.session_state.setdefault("user", None)
st.session_state.setdefault("chat", [])
st.session_state.setdefault("done_keys", set())
st.session_state.setdefault("running", False)

with st.sidebar:
    lang = st.radio("Язык / Тіл", ["Русский", "Қазақша"])
    if st.session_state["user"]:
        st.caption(f"👤 {st.session_state['user']}")
        if st.button("Выйти / Шығу", use_container_width=True):
            st.session_state["user"] = None
            st.rerun()
        page = st.radio(
            "Раздел / Бөлім",
            ["Аудит / Аудит", "ИИ-чат / ЖИ-чат", "Нормы / Нормалар"],
        )
    else:
        page = None

if not st.session_state["user"]:
    st.title("🏛️ Architectural AI Audit")
    t1, t2 = st.tabs(["Вход / Кіру", "Регистрация / Тіркелу"])
    with t1:
        u = st.text_input("Логин", value="student")
        p = st.text_input("Пароль", type="password", value="arch2026")
        if st.button("Войти", type="primary"):
            if st.session_state["users"].get(u.strip()) == pw_hash(p):
                st.session_state["user"] = u.strip()
                st.rerun()
            else:
                st.error("Неверный логин или пароль.")
    with t2:
        nu = st.text_input("Новый логин")
        np = st.text_input("Новый пароль", type="password")
        if st.button("Создать"):
            if nu.strip() and np:
                st.session_state["users"][nu.strip()] = pw_hash(np)
                st.session_state["user"] = nu.strip()
                st.rerun()
    if st.button("Войти как гость / Қонақ ретінде кіру"):
        st.session_state["user"] = "Гость"
        st.rerun()
    st.stop()
    out_lang = "казахском" if lang == "Қазақша" else "русском"

if page.startswith("Аудит"):
    st.title("🏛️ Экспресс-аудит планировки")
    c1, c2 = st.columns([1, 1.4])
    with c1:
        obj = st.selectbox("Объект", ["Квартира", "Частный дом", "Общественное/учебное", "Офис"])
        f_img = st.file_uploader("Чертёж / эскиз", type=["png", "jpg", "jpeg"], key="plan_uploader")

        img = None
        img_sig = st.session_state.get("plan_sig")
        if f_img is not None:
            raw = f_img.getvalue()
            img_sig = hashlib.md5(raw).hexdigest()
            img = Image.open(io.BytesIO(raw))
            st.session_state["plan_img"] = fit_img(img)
            st.session_state["plan_sig"] = img_sig
        elif st.session_state.get("plan_img") is not None:
            img = st.session_state["plan_img"]

        if img is not None:
            st.image(img, use_container_width=True)

        check_key = f"{img_sig}_{obj}_{lang}" if img_sig else None
        already = (check_key is not None) and (check_key in st.session_state["done_keys"]) and ("report" in st.session_state)
        is_disabled = (img is None) or already or st.session_state["running"]

        go = st.button(
            "✅ Проверено" if already else ("⏳ Проверка..." if st.session_state["running"] else "🚀 Проверить чертёж"),
            type="primary",
            disabled=is_disabled,
            use_container_width=True,
            key="check_plan_btn",
        )

    with c2:
        if go and img is not None and not already and not st.session_state["running"]:
            st.session_state["running"] = True
            prompt = (
                f"Ты архитектор-эксперт по нормам РК (СНиП, ҚНжЕ, ҚР ЕЖ). Отвечай строго на {out_lang} языке. "
                f"Объект: {obj}. Дай краткий разбор: 1) что на плане, 2) ошибки и нормы, 3) советы, 4) чего не хватает."
            )
            try:
                with st.spinner("Анализ..."):
                    st.session_state["report"] = ask_once([prompt, fit_img(img, 1024)], temp=0.25)
                    if check_key:
                        st.session_state["done_keys"].add(check_key)
                st.session_state["running"] = False
                st.rerun()
            except RuntimeError as e:
                st.session_state["running"] = False
                st.warning(str(e))

        if "report" in st.session_state:
            st.markdown(st.session_state["report"])
            st.download_button("Скачать .txt", st.session_state["report"].encode(), "audit.txt")

elif page.startswith("ИИ-чат"):
    st.title("💬 ИИ-ассистент архитектора")
    if st.button("Очистить чат"):
        st.session_state["chat"] = []
        st.rerun()
    for m in st.session_state["chat"]:
        with st.chat_message(m["role"]):
            st.markdown(m["text"])
    q = st.chat_input("Напишите вопрос...")
    if q:
        st.session_state["chat"].append({"role": "user", "text": q})
        with st.chat_message("user"):
            st.markdown(q)
        hist = "\n".join(f"{x['role']}: {x['text']}" for x in st.session_state["chat"][-4:])
        ctx = st.session_state.get("report", "")[:1000]
        sys_p = f"Ты ИИ-ассистент архитектора (нормы РК). Отвечай кратко и по делу на {out_lang} языке.\nАудит: {ctx}\nДиалог:\n{hist}"
        with st.chat_message("assistant"):
            try:
                ans = st.write_stream(stream_reply([sys_p]))
                st.session_state["chat"].append({"role": "assistant", "text": ans})
            except RuntimeError as e:
                st.warning(str(e))

else:
    st.title("📐 Нормы ҚНжЕ / ҚР ЕЖ")
    st.markdown(
        "| Элемент | Минимум |\n| :--- | :--- |\n"
        "| Прихожая / Кіреберіс | 1400–1500 мм |\n"
        "| Коридор / Дәліз | 1000–1200 мм |\n"
        "| Дверь / Есік | 800–900 мм |\n"
        "| Санузел (наружу) | 600–700 мм |\n"
        "| Лестница / Баспалдақ | 900–1000 мм |"
    )
