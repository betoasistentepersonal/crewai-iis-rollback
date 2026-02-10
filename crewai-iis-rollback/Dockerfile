# CrewAI IIS Rollback - Dockerfile
FROM python:3.11-slim

LABEL maintainer="betoasistentepersonal"
LABEL description="CrewAI application for IIS Rollback via SSH on Windows Server"

# Set working directory
WORKDIR /app

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1
ENV PIP_DISABLE_PIP_VERSION_CHECK=1

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements first for better caching
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY src/ ./src/
COPY scripts/ ./scripts/
COPY .env.example ./

# Make scripts executable
RUN chmod +x scripts/*.sh

# Create logs directory
RUN mkdir -p /app/logs

# Set entrypoint
ENTRYPOINT ["python", "-m", "src.main"]

# Default command (can be overridden)
CMD ["--help"]

# Expose port (if the app runs a web server)
EXPOSE 8080
