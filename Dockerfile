FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN groupadd --gid 10001 interopx && useradd --uid 10001 --gid 10001 --no-create-home interopx \
    && mkdir /app/var && chown interopx:interopx /app/var
COPY api/ api/
COPY benchmarks/ benchmarks/
COPY web/ web/
COPY run.py .
USER 10001:10001
EXPOSE 8765
CMD ["python", "run.py", "--host", "0.0.0.0", "--port", "8765"]
