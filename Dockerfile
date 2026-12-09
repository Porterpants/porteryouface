FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY . /app

ENV FLASK_APP=youface:app

EXPOSE 5005

CMD ["sh", "-c", "flask db upgrade && python youface.py"]
