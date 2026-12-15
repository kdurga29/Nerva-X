FROM python:3.12-slim
WORKDIR /app
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock && useradd -u 10001 -m codepulse
COPY codepulse codepulse
COPY codepulse_core codepulse_core
COPY demo demo
COPY run.py .
USER codepulse
ENV CODEPULSE_WEB_HOST=0.0.0.0
EXPOSE 8000
CMD ["sh","-c","exec python run.py --profile standard --with-worker --port ${PORT:-8000}"]
