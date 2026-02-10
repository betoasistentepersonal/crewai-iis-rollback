# CrewAI IIS Rollback Application

A production-ready CrewAI application for IIS rollback operations via SSH on Windows Server.

## Overview

This application uses CrewAI to orchestrate a complete IIS (Internet Information Services) rollback process. It connects to Windows Server via SSH and performs a 10-step rollback operation with full error handling and logging.

## Features

- **SSH Connection**: Secure connection to Windows Server using ssh2-style connection (Node.js style)
- **PowerShell Commands**: Executes PowerShell commands via SSH for IIS operations
- **Backup Detection**: Automatically detects backup format (.zip or folder)
- **IIS Operations**: Uses `appcmd` for site stop/start operations
- **File Operations**: Uses `robocopy` for file synchronization
- **Email Notifications**: Sends progress emails via Gmail API
- **Comprehensive Logging**: Full logging of all operations

## Project Structure

```
crewai-iis-rollback/
├── src/
│   ├── __init__.py
│   ├── main.py              # Entry point
│   ├── config/
│   │   └── settings.py      # Configuration
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── requirements_agent.py
│   │   ├── documentation_agent.py
│   │   ├── developer_agent.py
│   │   ├── debugger_agent.py
│   │   └── testing_agent.py
│   ├── tasks/
│   │   ├── __init__.py
│   │   ├── requirements_task.py
│   │   ├── documentation_task.py
│   │   ├── development_task.py
│   │   ├── debugging_task.py
│   │   └── testing_task.py
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── ssh_tool.py      # SSH connection + commands
│   │   ├── iis_tool.py      # IIS operations
│   │   ├── file_tool.py     # File operations
│   │   └── gmail_tool.py    # Send emails
│   └── services/
│       ├── __init__.py
│       ├── rollback_service.py  # Core rollback logic
│       └── email_service.py
├── tests/
│   ├── __init__.py
│   ├── test_rollback_service.py
│   ├── test_ssh_tool.py
│   └── test_integration.py
├── scripts/
│   └── run_rollback.sh
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
├── .dockerignore
├── .gitignore
├── README.md
└── CLAUDE.md
```

## Installation

### Using Docker

```bash
# Build the Docker image
docker build -t crewai-iis-rollback .

# Run with docker-compose
docker compose up
```

### Local Installation

```bash
# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Configure environment variables
cp .env.example .env
# Edit .env with your configuration
```

## Configuration

Copy `.env.example` to `.env` and configure the following:

```env
# SSH Configuration
SSH_HOST=your-server-ip
SSH_PORT=22
SSH_USERNAME=your-username
SSH_PASSWORD=your-password
SSH_KEY_PATH=path-to-private-key

# IIS Configuration
IIS_SITE_NAME=Default Web Site
IIS_BACKUP_PATH=C:\Backups
IIS_SITE_PATH=C:\inetpub\wwwroot

# Gmail Configuration (for notifications)
GMAIL_SENDER_EMAIL=your-email@gmail.com
GMAIL_APP_PASSWORD=your-app-password
GMAIL_RECIPIENT_EMAIL=recipient@example.com

# Application Settings
LOG_LEVEL=INFO
ROLLBACK_TIMEOUT=300
```

## Usage

### Command Line

```bash
# Run rollback
python -m src.main --backup-path "C:\Backups\site-backup-20240101"

# Run with specific site
python -m src.main --site-name "MyWebsite" --backup-path "C:\Backups\backup.zip"
```

### Docker

```bash
# Build
docker build -t crewai-iis-rollback .

# Run
docker run -e SSH_HOST=192.168.1.100 \
  -e SSH_USERNAME=admin \
  -e SSH_PASSWORD=password \
  -e IIS_SITE_NAME=MyWebsite \
  crewai-iis-rollback
```

## Rollback Process (10 Steps)

1. **SSH Connect**: Establish SSH connection to Windows Server
2. **Backup Detection**: Detect backup format (.zip or folder)
3. **ZIP Extraction**: If ZIP, create temp folder and extract using Expand-Archive
4. **Pre-Rollback Backup**: Create backup of current site state
5. **Stop IIS**: Stop the IIS site using `appcmd stop site`
6. **Delete Site Content**: Delete site content (keep root directory)
7. **Copy Backup**: Use robocopy to copy backup to site directory
8. **Start IIS**: Start the IIS site using `appcmd start site`
9. **Cleanup**: Remove temporary files
10. **Log Result**: Log rollback completion with details

## API Reference

### SSH Tool

```python
from src.tools.ssh_tool import SSHTool

ssh = SSHTool(host, username, password)
result = ssh.connect()
output = ssh.exec_command("powershell -Command 'Get-Process'")
ssh.disconnect()
```

### IIS Tool

```python
from src.tools.iis_tool import IISTool

iis = IISTool(ssh_tool)
iis.stop_site("MyWebsite")
iis.start_site("MyWebsite")
```

### Rollback Service

```python
from src.services.rollback_service import RollbackService

service = RollbackService(ssh_tool, iis_tool)
result = service.execute_rollback(backup_path, site_name)
```

## Testing

```bash
# Run all tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=src --cov-report=html

# Run specific test file
pytest tests/test_rollback_service.py -v
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Run tests
5. Submit a pull request

## License

MIT License - see LICENSE file for details

## Support

For issues and questions, please open a GitHub issue.
