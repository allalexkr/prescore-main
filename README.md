# AI Prescoring MVP

Производственный прототип на `Streamlit` для предварительной оценки соответствия кандидата вакансии.
Приложение принимает описание вакансии и резюме, извлекает текст из PDF или текстового поля, рассчитывает эвристический score, отправляет данные в OpenAI API и сохраняет историю оценок.

## Стек

* Python 3.13+
* Streamlit — веб-интерфейс
* OpenAI API — GPT-анализ резюме и вакансии
* `pdfplumber` — извлечение текста из PDF
* `python-dotenv` — локальная загрузка переменных окружения из `.env`
* `pydantic` — строгая валидация JSON-ответов GPT

## Структура проекта

* [app.py](app.py) — Streamlit UI, отображение результата, управление историей и скачивание JSON.
* [parser.py](parser.py) — извлечение и очистка текста резюме из PDF или текстового поля.
* [gpt_service.py](gpt_service.py) — вызов OpenAI API, retries, извлечение и валидация JSON-ответа.
* [scoring.py](scoring.py) — эвристическая оценка hard/soft/experience, история и финальный score.
* [models.py](models.py) — Pydantic-модели для GPT-ответа и истории.
* [requirements.txt](requirements.txt) — Python-зависимости проекта.
* [.streamlit/secrets.toml](.streamlit/secrets.toml) — локальные секреты для Streamlit. Файл не должен попадать в Git.
* [.env](.env) — локальные переменные окружения. Файл не должен попадать в Git.

## Быстрый запуск на Windows

1. Создать и активировать виртуальное окружение:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\activate
   ```

2. Установить зависимости:

   ```powershell
   python -m pip install -r requirements.txt
   ```

3. Создать файл локальных секретов:

   ```text
   .streamlit/secrets.toml
   ```

   Пример содержимого:

   ```toml
   OPENAI_API_KEY = "your_openai_api_key"
   OPENAI_MODEL = "gpt-4.1-mini"
   ```

4. Запустить приложение:

   ```powershell
   python -m streamlit run app.py
   ```

После запуска приложение будет доступно по адресу:

```text
http://localhost:8501
```

## Запуск через PyCharm

В PyCharm приложение лучше запускать не кнопкой `Run app.py`, а через терминал:

```powershell
python -m streamlit run app.py
```

Если запускать файл как обычный Python-скрипт:

```powershell
python app.py
```

Streamlit может показать предупреждения вида `missing ScriptRunContext`.

## Основная логика

Приложение объединяет две оценки:

* GPT-оценка — 55%
* Эвристическая оценка — 45%

Эвристика учитывает:

* совпадение hard skills между вакансией и резюме;
* упоминание опыта;
* наличие soft skills.

Финальный результат отображается как цветной KPI:

* красный — низкий score;
* жёлтый — средний score;
* зелёный — высокий score.

## История оценок

История сохраняется в файл:

```text
history.json
```

В интерфейсе можно:

* смотреть ранее оцененных кандидатов;
* сортировать кандидатов по финальному score;
* сравнивать двух кандидатов;
* скачивать результат оценки в JSON.

Файл `history.json` является локальным рабочим файлом и обычно не должен попадать в Git.

## Безопасность

Файлы с секретами не должны попадать в GitHub:

```text
.env
.streamlit/secrets.toml
history.json
```

Рекомендуемые правила для `.gitignore`:

```gitignore
# Python
__pycache__/
*.pyc

# Virtual environments
.venv/
venv/

# Secrets
.env
secrets.toml
.streamlit/secrets.toml

# Local generated data
history.json

# IDE
.idea/
.vscode/
```

## Деплой на Streamlit Cloud

Для деплоя на Streamlit Cloud в репозитории должны быть:

```text
app.py
gpt_service.py
models.py
parser.py
scoring.py
requirements.txt
README.md
```

Секреты не загружаются в GitHub.
В Streamlit Cloud их нужно добавить вручную:

```text
Manage app → Settings → Secrets
```

Пример:

```toml
OPENAI_API_KEY = "your_openai_api_key"
OPENAI_MODEL = "gpt-4.1-mini"
```

При создании приложения в Streamlit Cloud нужно указать главный файл:

```text
app.py
```

## Возможные проблемы

Если приложение не видит ключ OpenAI, проверьте:

1. Локально существует файл `.streamlit/secrets.toml`.
2. В нём есть переменная `OPENAI_API_KEY`.
3. На Streamlit Cloud секрет добавлен в `Manage app → Settings → Secrets`.
4. Название переменной написано точно так:

   ```toml
   OPENAI_API_KEY = "..."
   ```

Если не извлекается текст из PDF, проверьте, что PDF не является сканом без текстового слоя. В таком случае потребуется OCR, который в текущей версии проекта не реализован.
