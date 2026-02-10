#!/bin/bash
# CrewAI IIS Rollback - Run Script

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Default values
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IMAGE_NAME="crewai-iis-rollback"
CONTAINER_NAME="crewai-iis-rollback"

# Functions
log_info() {
    echo -e "${BLUE}[INFO]${NC} $(date '+%Y-%m-%d %H:%M:%S') - $1"
}

log_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $(date '+%Y-%m-%d %H:%M:%S') - $1"
}

log_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $(date '+%Y-%m-%d %H:%M:%S') - $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $(date '+%Y-%m-%d %H:%M:%S') - $1"
}

show_help() {
    echo "CrewAI IIS Rollback - Run Script"
    echo ""
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "Options:"
    echo "  -h, --help              Show this help message"
    echo "  -b, --backup PATH       Backup path to rollback to"
    echo "  -s, --site NAME         IIS site name (default: Default Web Site)"
    echo "  --build                 Build Docker image before running"
    echo "  --logs                  Show container logs"
    echo "  --status                Show container status"
    echo "  --stop                  Stop running container"
    echo "  --clean                 Stop and remove container"
    echo ""
    echo "Examples:"
    echo "  $0 --backup \"C:\\Backups\\site-backup-20240101\""
    echo "  $0 --site \"MyWebsite\" --backup \"C:\\Backups\\backup.zip\""
    echo "  $0 --build --backup \"C:\\Backups\\backup.zip\""
}

# Parse arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        -h|--help)
            show_help
            exit 0
            ;;
        -b|--backup)
            BACKUP_PATH="$2"
            shift 2
            ;;
        -s|--site)
            SITE_NAME="$2"
            shift 2
            ;;
        --build)
            BUILD=true
            shift
            ;;
        --logs)
            LOGS=true
            shift
            ;;
        --status)
            STATUS=true
            shift
            ;;
        --stop)
            STOP=true
            shift
            ;;
        --clean)
            CLEAN=true
            shift
            ;;
        *)
            log_error "Unknown option: $1"
            show_help
            exit 1
            ;;
    esac
done

# Build Docker image
if [[ "$BUILD" == true ]]; then
    log_info "Building Docker image: $IMAGE_NAME"
    docker build -t "$IMAGE_NAME" "$SCRIPT_DIR"
    log_success "Docker image built successfully"
fi

# Show status
if [[ "$STATUS" == true ]]; then
    if docker ps -a | grep -q "$CONTAINER_NAME"; then
        log_info "Container status:"
        docker ps -a --filter "name=$CONTAINER_NAME" --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
    else
        log_warning "Container '$CONTAINER_NAME' not found"
    fi
    exit 0
fi

# Show logs
if [[ "$LOGS" == true ]]; then
    log_info "Showing logs for container: $CONTAINER_NAME"
    docker logs -f "$CONTAINER_NAME" 2>&1
    exit 0
fi

# Stop container
if [[ "$STOP" == true ]]; then
    log_info "Stopping container: $CONTAINER_NAME"
    docker stop "$CONTAINER_NAME" 2>/dev/null || log_warning "Container not running"
    docker rm "$CONTAINER_NAME" 2>/dev/null || true
    log_success "Container stopped and removed"
    exit 0
fi

# Clean container
if [[ "$CLEAN" == true ]]; then
    log_info "Cleaning up container: $CONTAINER_NAME"
    docker stop "$CONTAINER_NAME" 2>/dev/null || true
    docker rm "$CONTAINER_NAME" 2>/dev/null || true
    docker rmi "$IMAGE_NAME" 2>/dev/null || log_warning "Image not found"
    log_success "Cleanup complete"
    exit 0
fi

# Check for .env file
if [[ ! -f "$SCRIPT_DIR/.env" ]]; then
    log_warning ".env file not found. Creating from .env.example..."
    if [[ -f "$SCRIPT_DIR/.env.example" ]]; then
        cp "$SCRIPT_DIR/.env.example" "$SCRIPT_DIR/.env"
        log_info "Please edit .env with your configuration"
        exit 1
    else
        log_error ".env.example not found"
        exit 1
    fi
fi

# Run rollback
log_info "Starting IIS Rollback..."

# Build docker run command
DOCKER_CMD="docker run --rm --name $CONTAINER_NAME"

# Add environment file
DOCKER_CMD="$DOCKER_CMD --env-file $SCRIPT_DIR/.env"

# Add volume mounts for logs
DOCKER_CMD="$DOCKER_CMD -v $SCRIPT_DIR/logs:/app/logs"

# Add default site name if provided
if [[ -n "$SITE_NAME" ]]; then
    DOCKER_CMD="$DOCKER_CMD -e IIS_SITE_NAME=$SITE_NAME"
fi

# Add the image name and backup path
DOCKER_CMD="$DOCKER_CMD $IMAGE_NAME --backup-path $BACKUP_PATH"

log_info "Executing: $DOCKER_CMD"

# Execute the command
eval "$DOCKER_CMD"

EXIT_CODE=$?

if [[ $EXIT_CODE -eq 0 ]]; then
    log_success "IIS Rollback completed successfully"
else
    log_error "IIS Rollback failed with exit code: $EXIT_CODE"
    exit $EXIT_CODE
fi
