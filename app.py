"""Streamlit interface for the prescoring MVP."""

import json
import logging
from datetime import datetime, timezone
from typing import Any

import streamlit as st

from parser import parse_resume
from scoring import (
    append_history,
    build_history_entry,
    calculate_final_score,
    calculate_heuristic_score,
    load_history,
)
from gpt_service import get_assessment
from models import HistoryEntry

logging.basicConfig(level=logging.INFO)


def utc_now() -> datetime:
    """Возвращает timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def _score_color(score: int) -> str:
    if score < 50:
        return "#d63447"
    if score < 75:
        return "#f7b731"
    return "#40c057"


def _render_score_block(score: int) -> None:
    color = _score_color(score)
    st.markdown(
        f"""
        <div style='background:{color};padding:24px;border-radius:12px;text-align:center;'>
            <p style='color:#fff;font-size:32px;margin:0;font-weight:bold;'>Финальный score</p>
            <p style='color:#fff;font-size:56px;margin:0;font-weight:800;'>{score}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _serialize_result(
    candidate_name: str,
    final_score: int,
    gpt_payload: dict[str, Any],
    heuristics: dict[str, Any],
) -> str:
    return json.dumps(
        {
            "candidate": candidate_name,
            "final_score": final_score,
            "gpt_response": gpt_payload,
            "heuristic": heuristics,
            "timestamp": utc_now().isoformat(),
        },
        ensure_ascii=False,
        indent=2,
    )


def _display_history(history_entries: list[HistoryEntry]) -> None:
    if not history_entries:
        st.info("История оценок пока пуста.")
        return

    sorted_history = sorted(
        history_entries,
        key=lambda item: item.final_score,
        reverse=True,
    )

    st.subheader("История кандидатов")

    rows = []
    for history_entry in sorted_history:
        rows.append(
            {
                "Кандидат": history_entry.candidate_name,
                "Финальный score": history_entry.final_score,
                "GPT score": history_entry.gpt_score,
                "Эвристика": history_entry.heuristic_score,
                "Дата": history_entry.timestamp.strftime("%Y-%m-%d %H:%M"),
            }
        )

    st.dataframe(rows, use_container_width=True)

    if len(sorted_history) >= 2:
        st.markdown("---")
        st.subheader("Сравнение кандидатов")

        options = {item.id: item for item in sorted_history}
        keys = list(options.keys())

        candidate_a_id = st.selectbox(
            "Кандидат 1",
            keys,
            format_func=lambda key: f"{options[key].candidate_name} ({options[key].final_score})",
        )

        candidate_b_id = st.selectbox(
            "Кандидат 2",
            keys,
            index=1,
            format_func=lambda key: f"{options[key].candidate_name} ({options[key].final_score})",
        )

        if candidate_a_id and candidate_b_id and candidate_a_id != candidate_b_id:
            left, right = st.columns(2)

            selected_candidates = (
                options[candidate_a_id],
                options[candidate_b_id],
            )

            for column, compared_entry in zip((left, right), selected_candidates):
                column.metric("Финальный score", compared_entry.final_score)
                column.metric("GPT score", compared_entry.gpt_score)
                column.metric("Эвристика", compared_entry.heuristic_score)

                column.write(
                    f"**Сильные стороны:** "
                    f"{', '.join(compared_entry.gpt_response.strong_sides or ['-'])}"
                )
                column.write(
                    f"**Слабые стороны:** "
                    f"{', '.join(compared_entry.gpt_response.weak_sides or ['-'])}"
                )
        else:
            st.warning("Выберите двух разных кандидатов для сравнения.")


def main() -> None:
    st.set_page_config(page_title="AI Prescoring", layout="wide")
    st.title("ИИ-прескоринг кандидатов")
    st.caption("Сервис для быстрой предварительной оценки соответствия вакансии и резюме.")

    with st.sidebar:
        st.header("Настройки")
        hard_weight = st.slider("Hard skills weight (%)", 20, 80, 60)
        experience_weight = st.slider("Experience weight (%)", 0, 60, 25)
        soft_weight = st.slider("Soft skills weight (%)", 0, 40, 15)
        st.markdown("Весовые коэффициенты нормализуются автоматически.")

    vacancy_input = st.text_area("Описание вакансии", value="", height=220) or ""

    candidate_name_input = (
        st.text_input(
            "Имя кандидата",
            value="",
            placeholder="Иван Иванов",
        )
        or ""
    )

    resume_upload = st.file_uploader(
        "Загрузите PDF резюме",
        type=["pdf"],
        accept_multiple_files=False,
    )

    resume_text_input = (
        st.text_area(
            "Или вставьте текст резюме",
            value="",
            height=200,
        )
        or ""
    )

    weights = {
        "hard": hard_weight,
        "experience": experience_weight,
        "soft": soft_weight,
    }

    submit = st.button("Оценить кандидата")

    if submit:
        vacancy_text = vacancy_input.strip()
        candidate_name = candidate_name_input.strip() or "Безымянный кандидат"

        if not vacancy_text:
            st.error("Текст вакансии обязателен для оценки.")
            return

        resume_bytes: bytes | None = None

        if resume_upload is not None:
            if isinstance(resume_upload, list):
                st.error("Загрузите только один PDF-файл.")
                return

            resume_bytes = resume_upload.getvalue()

        resume_content = parse_resume(resume_bytes, resume_text_input)

        if not resume_content:
            st.error("Не удалось извлечь текст резюме. Проверьте файл или вставьте текст вручную.")
            return

        with st.spinner("Анализируем соответствие..."):
            try:
                heuristic_details = calculate_heuristic_score(
                    vacancy_text,
                    resume_content,
                    weights,
                )

                gpt_response = get_assessment(
                    vacancy_text,
                    resume_content,
                )

                final_score = calculate_final_score(
                    heuristic_details["heuristic"],
                    gpt_response.score,
                )

                history_entry = build_history_entry(
                    candidate_name=candidate_name,
                    vacancy=vacancy_text,
                    assessment=gpt_response,
                    heuristic_details={
                        **heuristic_details,
                        "heuristic": final_score,
                    },
                    final_score=final_score,
                )

                append_history(history_entry)

            except Exception as error:
                logging.exception("Оценка отклонена")
                st.error(f"Не удалось выполнить оценку: {error}")
                return

        _render_score_block(history_entry.final_score)

        st.markdown("### Результаты GPT анализа")

        cols = st.columns(3)

        cols[0].write("**Сильные стороны:**")
        cols[0].write("* " + "\n* ".join(gpt_response.strong_sides or ["-"]))

        cols[1].write("**Слабые стороны:**")
        cols[1].write("* " + "\n* ".join(gpt_response.weak_sides or ["-"]))

        cols[2].write("**Чего не хватает:**")
        cols[2].write("* " + "\n* ".join(gpt_response.missing_skills or ["-"]))

        st.markdown("### Итоговое резюме")
        st.info(gpt_response.summary)

        serialized = _serialize_result(
            candidate_name=candidate_name,
            final_score=history_entry.final_score,
            gpt_payload=gpt_response.model_dump(),
            heuristics={
                "heuristic": heuristic_details["heuristic"],
                "ratios": heuristic_details["ratios"],
            },
        )

        file_timestamp = utc_now().strftime("%Y%m%d%H%M")

        st.download_button(
            label="Скачать результат в JSON",
            data=serialized,
            file_name=f"prescore_{candidate_name}_{file_timestamp}.json",
            mime="application/json",
        )

    st.markdown("---")
    _display_history(load_history())


if __name__ == "__main__":
    main()
