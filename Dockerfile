FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY agentdelta ./agentdelta
RUN pip install --no-cache-dir '.[aws]' && useradd --system --create-home app
USER app
EXPOSE 8080
CMD ["python", "-m", "agentdelta.runtime"]
