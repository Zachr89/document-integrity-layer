FROM python:3.11-slim

WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    git \
    && rm -rf /var/lib/apt/lists/*

# Copy project files
COPY pyproject.toml .
COPY document_integrity_layer/ ./document_integrity_layer/

# Install Python dependencies
RUN pip install --no-cache-dir -e .

# Create directory for Git repos
RUN mkdir -p /repos

WORKDIR /repos

# Expose web dashboard port
EXPOSE 8000

# Default command: run dashboard server
CMD ["dil-server"]
