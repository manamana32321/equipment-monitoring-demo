FROM python:3.13-slim
RUN pip install --no-cache-dir prometheus-client==0.26.0 websockets==17.4
WORKDIR /app
COPY app.py spec.py control.py discord_relay.py .
EXPOSE 8000
CMD ["python", "-u", "app.py"]
