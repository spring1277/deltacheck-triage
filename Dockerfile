FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN pip install --no-cache-dir -e .
# 컨테이너 실행 시 데모 파이프라인(합성→스코어→평가→HTML) 수행
CMD ["python", "-m", "deltatriage.cli", "demo"]
