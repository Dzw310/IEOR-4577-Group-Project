# The front end's image. Assignment 4, Step 6.
# Same idea as Step 2's Dockerfile: a pinned base, pinned packages, and the code
# copied in, so anyone who builds it gets exactly what you ran.
FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .

EXPOSE 8501
CMD ["streamlit", "run", "app.py", "--server.port=8501", "--server.address=0.0.0.0"]
