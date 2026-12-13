FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY oracle_free_vps_slot_snag.py .
RUN useradd -m snag && mkdir -p /state && chown snag /state
USER snag
ENTRYPOINT ["python3","oracle_free_vps_slot_snag.py","run","--config","/state/config.json","--state-dir","/state"]
