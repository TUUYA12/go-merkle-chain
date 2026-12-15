import json
import logging
import os
import re
from dotenv import load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_gigachat import GigaChat
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from src.loader import load_all_documents

load_dotenv()

llm_client = None
knowledge_base = []
tfidf_vectorizer = None
tfidf_matrix = None


def init_llm():
    global llm_client
    if llm_client or not os.getenv("GIGACHAT_CREDENTIALS"):
        return
    try:
        from gigachat import GigaChat as DirectGigaChat
        active_model = None
        with DirectGigaChat(credentials=os.getenv("GIGACHAT_CREDENTIALS"), verify_ssl_certs=False) as client:
            for m in client.get_models().data:
                if "embed" not in m.id_.lower():
                    active_model = m.id_
                    break

        llm_client = GigaChat(
            credentials=os.getenv("GIGACHAT_CREDENTIALS"),
            model=active_model or "GigaChat-2",
            verify_ssl_certs=False,
            temperature=0.1,
        )
        logging.info(f"Подключен GigaChat: {active_model}")
    except Exception as e:
        logging.error(f"Ошибка подключения GigaChat: {e}")


def build_index(data_dir: str = "data"):
    load_dotenv(override=True)
    global knowledge_base, tfidf_vectorizer, tfidf_matrix
    init_llm()

    knowledge_base = load_all_documents(data_dir)
    if not knowledge_base:
        tfidf_vectorizer = None
        tfidf_matrix = None
        logging.warning("База знаний пуста. Загрузите файлы в папку data/.")
        return 0

    corpus = [doc["lower_text"] for doc in knowledge_base]
    tfidf_vectorizer = TfidfVectorizer(ngram_range=(1, 2), max_features=50000)
    tfidf_matrix = tfidf_vectorizer.fit_transform(corpus)
    logging.info(f"Индекс построен: {len(knowledge_base)} фрагментов.")
    return len(knowledge_base)


def expand_query_bilingual(question: str) -> str:
    """Расширяет запрос синонимами и английским переводом, если база на английском."""
    if not llm_client:
        return question
    try:
        msg = [
            SystemMessage(content=(
                "Выдели ключевые слова из запроса пользователя и добавь их перевод на английский и синонимы "
                "через пробел (для поиска по базе данных). Верни ТОЛЬКО слова через пробел без пояснений. "
                "Пример: 'игровой ноутбук' -> 'игровой ноутбук gaming notebook laptop'"
            )),
            HumanMessage(content=question),
        ]
        expanded = llm_client.invoke(msg).content.strip()
        return f"{question} {expanded}"
    except Exception:
        return question


def search_documents(question: str, k: int = 4) -> list[dict]:
    if not knowledge_base or tfidf_vectorizer is None:
        return []

    expanded_q = expand_query_bilingual(question).lower().strip()
    q_vec = tfidf_vectorizer.transform([expanded_q])
    cos_scores = cosine_similarity(q_vec, tfidf_matrix).flatten()

    words = [w[:-2] if len(w) > 4 else w for w in re.sub(r"[^а-яёa-z0-9\s]", " ", expanded_q).split() if len(w) >= 3]

    scored = []
    for idx, doc in enumerate(knowledge_base):
        score = float(cos_scores[idx]) * 10
        if words:
            word_hits = sum(1 for w in words if w in doc["lower_text"])
            score += word_hits * 0.4
        if score > 0.1:
            scored.append((score, doc))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [item[1] for item in scored[:k]]


def classify_intent(question: str) -> tuple[str, str]:
    global llm_client
    q_clean = question.strip()
    if len(q_clean) < 2:
        return "smalltalk", "Напишите ваш вопрос по загруженным документам или каталогу."

    if not llm_client:
        return "work_query", ""

    prompt = [
        SystemMessage(content=(
            "Ты — маршрутизатор корпоративного ИИ-ассистента. Верни ТОЛЬКО валидный JSON без markdown:\n"
            '{"intent": "work_query" | "smalltalk", "reply": "вежливый ответ, если smalltalk"}\n'
            "- 'smalltalk': приветствия ('привет'), благодарности ('спасибо'), вопросы о тебе ('что ты умеешь', 'кто ты') "
            "или бессмысленные междометия ('что', 'ааа'). В поле 'reply' кратко расскажи, что ты ИИ-ассистент по загруженной "
            "базе знаний: умеешь искать товары/информацию, считать цифры и сравнивать варианты.\n"
            "- 'work_query': любые запросы, связанные с поиском, товарами, документами, ценами, характеристиками или расчётами."
        )),
        HumanMessage(content=q_clean),
    ]
    try:
        raw = llm_client.invoke(prompt).content
        data = json.loads(re.sub(r"```json|```", "", raw).strip())
        if data.get("intent") == "smalltalk" and data.get("reply"):
            return "smalltalk", data["reply"]
    except Exception:
        pass
    return "work_query", ""


def ask_assistant(question: str, role_prompt: str, mode: str = "rag", k: int = 4) -> tuple[str, list[str]]:
    if not llm_client:
        init_llm()
    if not llm_client:
        return "Ошибка: не настроен GIGACHAT_CREDENTIALS в файле .env", []

    if not knowledge_base:
        build_index()
    if not knowledge_base:
        return "База знаний пуста. Пожалуйста, загрузите файлы (PDF, DOCX, Excel, CSV, TXT) в боковой панели.", []

    intent, guard_reply = classify_intent(question)
    if intent == "smalltalk":
        return guard_reply, []

    relevant_docs = search_documents(question, k=k if mode == "rag" else max(k, 6))

    if not relevant_docs:
        return (
            "В загруженных документах не найдено точной информации по вашему запросу. "
            "Попробуйте уточнить название или характеристики.",
            [],
        )

    context_blocks = [f"[Источник: {d['source']}]\n{d['text']}" for d in relevant_docs]
    context_text = "\n\n---\n\n".join(context_blocks)

    if "Аналитик" in mode:
        mode_instruction = (
            "Режим АНАЛИТИКА: внимательно проверь цифры, цены и показатели в выписке. "
            "Сделай точный расчёт или сводку на русском языке и укажи источники."
        )
    elif "Критик" in mode:
        mode_instruction = (
            "Режим ЭКСПЕРТА-СРАВНЕНИЯ: сравни найденные варианты между собой по плюсам, минусам, "
            "цене или характеристикам на русском языке и дай чёткую рекомендацию."
        )
    else:
        mode_instruction = (
            "Режим КОНСУЛЬТАНТА: отвечай строго на основе приведённых фрагментов документов на русском языке "
            "(даже если сами документы на английском). Не выдумывай факты. В конце укажи источники."
        )

    system_msg = f"{role_prompt}\n\n{mode_instruction}"
    messages = [
        SystemMessage(content=system_msg),
        HumanMessage(content=f"Фрагменты из базы знаний:\n\n{context_text}\n\nВопрос пользователя: {question}"),
    ]

    answer = llm_client.invoke(messages).content
    return answer, context_blocks
