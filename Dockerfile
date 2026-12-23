FROM python:3.10-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home dotsales && mkdir -p dotsales/assets && chown -R dotsales:dotsales /app
USER dotsales
EXPOSE 8000
CMD ["bash", "/app/entrypoint.sh"]
