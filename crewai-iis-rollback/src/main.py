"""
CrewAI IIS Rollback - Entry Point

This is the main entry point for the CrewAI IIS Rollback application.
It orchestrates the rollback process using CrewAI agents.
"""

import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

from loguru import logger

from src.config.settings import get_settings, Settings
from src.tools.ssh_tool import SSHTool
from src.tools.iis_tool import IISTool
from src.tools.file_tool import FileTool
from src.services.rollback_service import RollbackService
from src.services.email_service import EmailService

# Configure logging
def setup_logging(log_level: str = "INFO", log_file: Optional[str] = None):
    """Configure logging for the application."""
    
    # Remove default handler
    logger.remove()
    
    # Add console handler
    log_format = (
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{message}</cyan>"
    )
    
    logger.add(sys.stdout, format=log_format, level=log_level)
    
    # Add file handler if log_file is specified
    if log_file:
        logger.add(log_file, format=log_format, level=log_level, rotation="10 MB")


def parse_arguments():
    """Parse command line arguments."""
    
    parser = argparse.ArgumentParser(
        description="CrewAI IIS Rollback - Rollback IIS websites via SSH"
    )
    
    parser.add_argument(
        "--backup-path",
        type=str,
        required=True,
        help="Path to the backup to restore (ZIP file or folder)",
    )
    
    parser.add_argument(
        "--site-name",
        type=str,
        default=None,
        help="Name of the IIS site to rollback (default: from settings)",
    )
    
    parser.add_argument(
        "--site-path",
        type=str,
        default=None,
        help="Path to the IIS site root (default: from settings)",
    )
    
    parser.add_argument(
        "--create-backup",
        action="store_true",
        default=True,
        help="Create a preventive backup before rollback (default: True)",
    )
    
    parser.add_argument(
        "--no-create-backup",
        action="store_false",
        dest="create_backup",
        help="Skip creating a preventive backup",
    )
    
    parser.add_argument(
        "--send-email",
        action="store_true",
        default=False,
        help="Send email notification on completion",
    )
    
    parser.add_argument(
        "--log-level",
        type=str,
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level",
    )
    
    parser.add_argument(
        "--dry-run",
        action="store_true",
        default=False,
        help="Run in dry-run mode (no actual changes)",
    )
    
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="Path to configuration file",
    )
    
    return parser.parse_args()


def run_rollback(
    backup_path: str,
    site_name: Optional[str] = None,
    site_path: Optional[str] = None,
    create_backup: bool = True,
    send_email: bool = False,
    dry_run: bool = False,
) -> dict:
    """
    Execute the rollback process.
    
    Args:
        backup_path: Path to backup file/folder
        site_name: IIS site name (uses settings default if not provided)
        site_path: IIS site root path (uses settings default if not provided)
        create_backup: Whether to create preventive backup
        send_email: Whether to send email notification
        dry_run: Run without making changes
        
    Returns:
        dict: Rollback result with status and details
    """
    start_time = datetime.now()
    logger.info("=" * 60)
    logger.info("Starting IIS Rollback Process")
    logger.info("=" * 60)
    
    # Load settings
    settings = get_settings()
    
    # Use defaults from settings if not provided
    site_name = site_name or settings.iis.site_name
    site_path = site_path or settings.iis.site_path
    
    result = {
        "success": False,
        "site_name": site_name,
        "backup_path": backup_path,
        "start_time": start_time.isoformat(),
        "end_time": None,
        "duration_seconds": 0,
        "steps_completed": 0,
        "error": None,
        "details": {},
    }
    
    try:
        # Initialize tools
        logger.info("Initializing SSH connection...")
        ssh_tool = SSHTool()
        
        # Connect to server
        if not dry_run:
            ssh_tool.connect()
            logger.success = True
            logger.info(f"Connected to {ssh_tool.host}")
        else:
            logger.info(f"[DRY RUN] Would connect to SSH host")
        
        # Initialize other tools
        iis_tool = IISTool(ssh_tool)
        file_tool = FileTool(ssh_tool)
        rollback_service = RollbackService(
            ssh_tool=ssh_tool,
            iis_tool=iis_tool,
            file_tool=file_tool,
        )
        
        # Execute rollback
        if dry_run:
            logger.info("[DRY RUN] Would execute rollback process")
            rollback_result = rollback_service.dry_run_rollback(
                backup_path=backup_path,
                site_name=site_name,
                site_path=site_path,
                create_backup=create_backup,
            )
        else:
            rollback_result = rollback_service.execute_rollback(
                backup_path=backup_path,
                site_name=site_name,
                site_path=site_path,
                create_backup=create_backup,
            )
        
        result["success"] = rollback_result.success
        result["details"] = rollback_result.model_dump()
        result["steps_completed"] = len(rollback_result.steps) if rollback_result.steps else 0
        
        # Send email notification if requested
        if send_email and not dry_run:
            try:
                email_service = EmailService()
                if settings.gmail.enabled:
                    email_service.send_rollback_notification(
                        site_name=site_name,
                        backup_path=backup_path,
                        success=rollback_result.success,
                        details=rollback_result,
                    )
                    logger.info("Email notification sent")
                else:
                    logger.warning("Email notifications disabled in settings")
            except Exception as e:
                logger.error(f"Failed to send email: {e}")
        
        # Disconnect SSH
        if not dry_run:
            ssh_tool.disconnect()
        
    except Exception as e:
        logger.error(f"Rollback failed: {e}")
        result["error"] = str(e)
        result["success"] = False
    
    finally:
        end_time = datetime.now()
        result["end_time"] = end_time.isoformat()
        result["duration_seconds"] = (end_time - start_time).total_seconds()
        
        logger.info("=" * 60)
        logger.info(f"Rollback Process Completed: {'SUCCESS' if result['success'] else 'FAILED'}")
        logger.info(f"Duration: {result['duration_seconds']:.2f} seconds")
        logger.info("=" * 60)
    
    return result


def main():
    """Main entry point."""
    
    # Parse arguments
    args = parse_arguments()
    
    # Setup logging
    settings = get_settings()
    log_level = getattr(args, "log_level", None) or settings.app.log_level
    log_file = settings.app.log_file
    if log_file:
        log_file = str(log_file)
    
    setup_logging(log_level=log_level, log_file=log_file)
    
    # Print configuration summary
    logger.info("CrewAI IIS Rollback - Starting")
    logger.info(f"Backup Path: {args.backup_path}")
    logger.info(f"Site Name: {args.site_name or settings.iis.site_name}")
    logger.info(f"Create Backup: {args.create_backup}")
    logger.info(f"Dry Run: {args.dry_run}")
    
    # Execute rollback
    result = run_rollback(
        backup_path=args.backup_path,
        site_name=args.site_name,
        site_path=args.site_path,
        create_backup=args.create_backup,
        send_email=args.send_email,
        dry_run=args.dry_run,
    )
    
    # Exit with appropriate code
    sys.exit(0 if result["success"] else 1)


if __name__ == "__main__":
    main()
