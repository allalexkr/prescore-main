"""OpenAI powered scoring service with strict schema enforcement."""

import json
import logging
import os
import time

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError
from openai.types.chat import (
    ChatCompletionMessageParam,
    ChatCompletionSystemMessageParam,
    ChatCompletionUserMessageParam,
)
from pydantic import ValidationError

from models import AssessmentResponse

try:
    import streamlit as st
except ImportError:
    st = None

load_dotenv()

SYSTEM_PROMPT = (
    "Ты профессиональный HR-аналитик. Оцени соответствие кандидата вакансии. "
    "Верни валидный JSON строго в формате, указанном в инструкции. "
    "Строковые поля не должны содержать переносов строк; если они нужны, используй '\\n'."
)


def _get_config_value(name: str, default: str | None = None) -> str | None:
    """
    Получает значение из Streamlit secrets или из переменных окружения.

    Локально:
        .streamlit/secrets.toml
        или .env

    На Streamlit Cloud:
        Manage app -> Settings -> Secrets
    """

    if st is not None:
        try:
            value = st.secrets.get(name)

            if value is not None:
                return str(value)

        except (RuntimeError, KeyError, FileNotFoundError):
            pass

    return os.getenv(name, default)


def _get_client() -> OpenAI:
    api_key = _get_config_value("OPENAI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "OPENAI_API_KEY не найден. "
            "Добавьте его в .streamlit/secrets.toml локально "
            "или в Streamlit Cloud -> Manage app -> Settings -> Secrets."
        )

    return OpenAI(api_key=api_key)


def _get_model_name() -> str:
    return _get_config_value("OPENAI_MODEL", "gpt-4.1-mini") or "gpt-4.1-mini"


def _extract_json_payload(raw_text: str) -> str:
    start = raw_text.find("{")
    end = raw_text.rfind("}")

    if start != -1 and end != -1 and end > start:
        return raw_text[start: end + 1]

    return raw_text


def _strip_code_block(text: str) -> str:
    trimmed = text.strip()

    if trimmed.startswith("```") and trimmed.endswith("```"):
        lines = trimmed.splitlines()

        if len(lines) >= 2:
            return "\n".join(lines[1:-1]).strip()

        return trimmed.strip("`\n ")

    return trimmed


def _sanitize_json(raw: str) -> str:
    buffer: list[str] = []
    in_string = False
    escaped = False

    for char in raw:
        if char == '"' and not escaped:
            in_string = not in_string

        if char == "\\" and not escaped:
            escaped = True
            buffer.append(char)
            continue

        if char == "\r" and in_string:
            buffer.append("\\r")
            escaped = False
            continue

        if char == "\n" and in_string:
            buffer.append("\\n")
            escaped = False
            continue

        buffer.append(char)
        escaped = False

    return "".join(buffer)


def _repair_json(payload: str) -> str:
    if payload.count('"') % 2 != 0:
        payload += '"'

    open_braces = payload.count("{") - payload.count("}")

    if open_braces > 0:
        payload += "}" * open_braces

    return payload


def _build_messages(vacancy: str, resume: str) -> list[ChatCompletionMessageParam]:
    """Собирает сообщения для OpenAI Chat Completions с корректной типизацией."""

    system_message: ChatCompletionSystemMessageParam = {
        "role": "system",
        "content": SYSTEM_PROMPT,
    }

    user_message: ChatCompletionUserMessageParam = {
        "role": "user",
        "content": (
            f"Вакансия:\n{vacancy.strip()}\n\n"
            f"Резюме:\n{resume.strip()}\n\n"
            "Верни ответ только как JSON в формате: "
            '{"score": int, '
            '"strong_sides": ["..."], '
            '"weak_sides": ["..."], '
            '"missing_skills": ["..."], '
            '"summary": "..."}.\n\n'
            "score должен быть числом от 0 до 100."
        ),
    }

    return [system_message, user_message]


def get_assessment(vacancy: str, resume: str, retries: int = 3) -> AssessmentResponse:
    """Вызывает OpenAI и валидирует ответ через AssessmentResponse."""

    if not vacancy or not resume:
        raise ValueError("Vacancy and resume text are required to run GPT assessment.")

    client = _get_client()
    model_name = _get_model_name()
    messages = _build_messages(vacancy, resume)

    for attempt in range(1, retries + 1):
        try:
            response = client.chat.completions.create(
                model=model_name,
                messages=messages,
                temperature=0,
                stream=False,
            )

        except OpenAIError:
            logging.exception("OpenAI API request failed")

            if attempt == retries:
                raise

            time.sleep(1)
            continue

        content = response.choices[0].message.content or ""

        payload = _strip_code_block(content)
        payload = _extract_json_payload(payload)
        payload = payload.strip()
        payload = _sanitize_json(payload)
        payload = _repair_json(payload)

        try:
            parsed = json.loads(payload, strict=False)
            assessment = AssessmentResponse.model_validate(parsed)
            return assessment

        except (json.JSONDecodeError, ValidationError) as error:
            logging.warning(
                "GPT assessment response validation failed on attempt %s: %s",
                attempt,
                error,
            )

            if attempt == retries:
                raise RuntimeError(
                    "Failed to produce a valid assessment JSON after retries."
                ) from error

            time.sleep(1)
            continue

    raise RuntimeError("Unable to get assessment from GPT service.")
