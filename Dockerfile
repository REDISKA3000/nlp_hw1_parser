FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py parser.py law_aliases.json ./
USER 10001
EXPOSE 8978
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8978"]
