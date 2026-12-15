import os
import requests
import streamlit as st
import base64

def get_files_for_blockchain() -> list[dict]:
    """Собирает все файлы из папки data/ в формате для отправки в Go-сервер."""
    payload = []
    if not os.path.exists(DATA_DIR):
        return payload
    for fname in sorted(os.listdir(DATA_DIR)):
        fpath = os.path.join(DATA_DIR, fname)
        if os.path.isfile(fpath):
            with open(fpath, "rb") as f:
                content_b64 = base64.b64encode(f.read()).decode("utf-8")
            payload.append({"name": fname, "content": content_b64})
    return payload


st.set_page_config(page_title="AI Бизнес-Ассистент", page_icon="💼", layout="wide")

DATA_DIR = "data"
ENV_FILE = ".env"
os.makedirs(DATA_DIR, exist_ok=True)


def save_api_key(key: str):
    """Сохраняет API-ключ в .env рядом с программой и обновляет окружение."""
    key = key.strip().strip('"').strip("'")
    os.environ["GIGACHAT_CREDENTIALS"] = key
    with open(ENV_FILE, "w", encoding="utf-8") as f:
        f.write(f'GIGACHAT_CREDENTIALS="{key}"\n')


def get_saved_key() -> str:
    if os.getenv("GIGACHAT_CREDENTIALS"):
        return os.getenv("GIGACHAT_CREDENTIALS")
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE, "r", encoding="utf-8") as f:
            for line in f:
                if line.startswith("GIGACHAT_CREDENTIALS="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


ROLE_PRESETS = {
    "🛒 Консультант по товарам / прайсу": (
        "Ты — вежливый менеджер-консультант по продажам. Помогай клиенту подобрать товар или услугу "
        "строго из прайс-листа, называй точные цены и характеристики."
    ),
    "⚖️ Юрист / Проверка договоров": (
        "Ты — внимательный корпоративный юрист. Анализируй пункты договоров и регламентов, "
        "подсвечивай риски, штрафы, сроки и скрытые условия."
    ),
    "📚 База знаний компании (HR / Поддержка)": (
        "Ты — внутренний ассистент поддержки сотрудников. Отвечай чётко по регламентам и инструкциям компании."
    ),
    "✏️ Своя настройка (ввести вручную)": "",
}

with st.sidebar:
    st.header("🔑 1. Ключ доступа GigaChat")
    current_key = get_saved_key()
    api_key_input = st.text_input(
        "Вставьте Authorization Key:",
        value=current_key,
        type="password",
        placeholder="Введите ключ от Сбера...",
    )
    if st.button("✅ Сохранить ключ и подключить", use_container_width=True):
        if api_key_input.strip():
            save_api_key(api_key_input)
            try:
                session = requests.Session()
                session.trust_env = False
                session.post("http://127.0.0", timeout=15)
                st.success("Ключ сохранён и активирован!")
            except Exception:
                st.success("Ключ сохранён!")
        else:
            st.warning("Поле ключа пустое.")

    st.caption("Бесплатный ключ можно получить за 2 минуты на [developers.sber.ru](https://sber.ru)")

    st.markdown("---")
    st.header("📂 2. База знаний (файлы)")
    uploaded_files = st.file_uploader(
        "Загрузите прайсы или документы:",
        type=["pdf", "docx", "xlsx", "xls", "csv", "txt"],
        accept_multiple_files=True,
    )

    if uploaded_files:
        if st.button("💾 Сохранить и обновить базу", use_container_width=True):
            for uf in uploaded_files:
                with open(os.path.join(DATA_DIR, uf.name), "wb") as f:
                    f.write(uf.getbuffer())
            try:
                session = requests.Session()
                session.trust_env = False
                res = session.post("http://127.0.0", timeout=30).json()
                st.success(f"Готово! Проиндексировано фрагментов: {res.get('chunks_loaded', 0)}")
            except Exception as e:
                st.error(f"Ошибка обновления индекса: {e}")

    current_files = [f for f in os.listdir(DATA_DIR) if os.path.isfile(os.path.join(DATA_DIR, f))]
    if current_files:
        st.caption(f"Файлов в базе ({len(current_files)}): " + ", ".join(current_files))
    else:
        st.info("Загрузите хотя бы один файл (PDF, Word, Excel, CSV, TXT).")
    st.markdown("---")
    st.header("🛡️ 2.5. Реестр Go-Блокчейн")
    col1, col2 = st.columns(2)
    with col1:
        if st.button("🔒 Записать", use_container_width=True):
            try:
                s = requests.Session()
                s.trust_env = False
                res = s.post("http://localhost:8080/commit", json=get_files_for_blockchain(), timeout=5).json()

                st.success(f"Блок #{res['index']} записан!")
                st.caption(f"Root: `{res['merkle_root'][:16]}...`")
            except Exception:
                st.error("Go-сервер (8080) не запущен.")

    with col2:
        if st.button("🔍 Проверить", use_container_width=True):
            try:
                s = requests.Session()
                s.trust_env = False
                res = s.post("http://localhost:8080/verify", json=get_files_for_blockchain(), timeout=5).json()

                if res.get("valid"):
                    st.success(f"Блок #{res['block_index']}: Файлы подлинные!")
                else:
                    st.error("⚠️ ВНИМАНИЕ! Файлы были изменены!")
            except Exception:
                st.error("Go-сервер (8080) не запущен.")


    st.markdown("---")
    st.header("🎭 3. Настройка роли ИИ")
    selected_preset = st.selectbox("Выберите специализацию:", list(ROLE_PRESETS.keys()))

    if selected_preset == "✏️ Своя настройка (ввести вручную)":
        role_prompt = st.text_area(
            "Опишите роль ассистента:",
            value="Ты — эксперт по документам. Отвечай точно и по делу.",
            height=100,
        )
    else:
        role_prompt = ROLE_PRESETS[selected_preset]

    agent_mode = st.radio(
        "Режим работы:",
        [
            "🔍 Консультант (Поиск по базе)",
            "📊 Аналитик (Цифры и цены)",
            "⚖️ Критик (Сравнение вариантов)",
        ],
    )
    k_docs = st.slider("Глубина поиска (фрагментов):", 2, 10, 4)

    st.markdown("---")
    if st.button("🗑️ Очистить чат", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

st.title("💼 Корпоративный ИИ-Ассистент по документам")
st.caption("Локальная обработка данных | Поддержка PDF, Word, Excel, CSV, TXT")

if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("sources"):
            with st.expander("📎 Использованные фрагменты документов"):
                for src in msg["sources"]:
                    st.text(src)

if prompt := st.chat_input("Задайте вопрос по вашим документам или прайсу..."):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Анализирую документы..."):
            try:
                session = requests.Session()
                session.trust_env = False
                resp = session.post(
                    "http://127.0.0",
                    json={
                        "question": prompt,
                        "role_prompt": role_prompt,
                        "mode": agent_mode,
                        "k": k_docs,
                    },
                    timeout=60,
                )
                data = resp.json()
                answer = data.get("answer", "Нет ответа")
                sources = data.get("sources", [])

                st.markdown(answer)
                if sources:
                    with st.expander("📎 Использованные фрагменты документов"):
                        for src in sources:
                            st.text(src)

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": answer,
                    "sources": sources,
                })
            except Exception as e:
                st.error(f"Ошибка подключения к локальному модулю: {e}")
