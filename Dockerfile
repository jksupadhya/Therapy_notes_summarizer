
FROM node:20-alpine AS frontend-builder
WORKDIR /app/frontend

COPY frontend/package*.json ./
RUN npm install

COPY frontend/ ./
RUN npm run build

# Stage 2: Python Backend Runtime
FROM python:3.10-slim

# Install system dependencies (ffmpeg for audio processing, libasound2 for speech)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libasound2 \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python requirements
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend code, AI helpers, trained models, data and samples
COPY backend/ ./backend/
COPY utils/ ./utils/
COPY ml/ ./ml/
COPY data/ ./data/
COPY samples/ ./samples/

# Copy built frontend from Stage 1 into frontend/dist
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

# Set production environment variables
ENV HOST=0.0.0.0
ENV PORT=8000
ENV RELOAD=false
ENV PYTHONUNBUFFERED=1

# Expose port (Render / Railway / Cloud Run will set $PORT dynamically)
EXPOSE 8000

# Start unified application
CMD ["python", "backend/main.py"]
