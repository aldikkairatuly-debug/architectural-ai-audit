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
                value=False,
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
                try:
                    chat_pil_img = fit_img(
                        Image.open(io.BytesIO(c_up.getvalue())).convert("RGB"),
                        max_side=768,
                    )
                    st.image(chat_pil_img, width=220)
                except Exception:
                    st.error("Не удалось открыть вложение. Загрузите корректный файл PNG или JPG.")

    st.markdown("")
    for m in st.session_state["chat_messages"]:
        with st.chat_message(m["role"], avatar="🧑‍🎓" if m["role"] == "user" else "🏛️"):
            st.markdown(m["content"])

    typed_msg = st.chat_input(t["chat_placeholder"])
    msg_to_send = typed_msg or quick_msg
    if msg_to_send:
        out_lang = "казахском" if lang == "Қазақша" else "русском"
        st.session_state["chat_messages"].append({"role": "user", "content": msg_to_send})
        with st.chat_message("user", avatar="🧑‍🎓"):
            st.markdown(msg_to_send)

        hist = "\n".join(
            [
                f"{'Пользователь' if x['role'] == 'user' else 'Ассистент'}: {x['content'][:300]}"
                for x in st.session_state["chat_messages"][-3:]
            ]
        )
        aud_ctx = (
            f"\nОтчёт аудита:\n{st.session_state['audit_report'][:700]}\n"
            if st.session_state.get("audit_report")
            else ""
        )
        sys_chat = (
            f"ИИ-ассистент архитектора (нормы РК: СНиП, ҚНжЕ, ҚР ЕЖ). Язык: {out_lang}. Кратко и по делу.{aud_ctx}\n"
            f"Диалог:\n{hist}\nВопрос: {msg_to_send}"
        )
        payload = [sys_chat]
        if chat_pil_img is not None:
            payload.append(chat_pil_img)
        elif send_base_img and st.session_state.get("current_image") is not None:
            payload.append(st.session_state["current_image"])

        with st.chat_message("assistant", avatar="🏛️"):
            try:
                ans = st.write_stream(stream_reply(payload, temp=0.4))
                st.session_state["chat_messages"].append({"role": "assistant", "content": ans})
            except Exception as e:
                st.warning(str(e))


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
