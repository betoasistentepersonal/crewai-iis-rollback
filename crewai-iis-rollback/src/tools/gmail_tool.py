"""
CrewAI IIS Rollback - Gmail Tool

This module provides Gmail API integration for sending email notifications.
"""

import logging
from dataclasses import dataclass
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from src.config.settings import get_settings

logger = logging.getLogger(__name__)


class EmailResult(BaseModel):
    """Result of an email send operation."""
    
    success: bool = Field(..., description="Whether the email was sent")
    recipient: str = Field(..., description="Recipient email address")
    subject: str = Field(..., description="Email subject")
    error_message: Optional[str] = Field(default=None, description="Error message if failed")


class EmailTemplate(BaseModel):
    """Email template for notifications."""
    
    subject: str = Field(..., description="Email subject template")
    body_html: str = Field(..., description="HTML email body template")
    body_text: str = Field(..., description="Plain text email body template")


class GmailTool:
    """
    Gmail Tool for sending email notifications.
    
    This class provides methods to send emails via Gmail SMTP or Gmail API.
    
    Prerequisites:
    1. Enable Gmail API in Google Cloud Console
    2. Create OAuth credentials or use App Password
    3. For App Password: Enable 2FA, generate app password
    
    Example:
        ```python
        gmail = GmailTool()
        gmail.send_notification(
            subject="IIS Rollback Completed",
            body="Rollback completed successfully for site MyWebsite"
        )
        ```
    """
    
    # Default email templates
    DEFAULT_TEMPLATES = {
        "rollback_started": EmailTemplate(
            subject="[IIS Rollback] Started - {site_name}",
            body_html="""
            <html>
            <body>
                <h2>IIS Rollback Started</h2>
                <p><strong>Site:</strong> {site_name}</p>
                <p><strong>Backup:</strong> {backup_path}</p>
                <p><strong>Time:</strong> {timestamp}</p>
                <p><strong>Status:</strong> In Progress</p>
            </body>
            </html>
            """,
            body_text="""
            IIS Rollback Started
            
            Site: {site_name}
            Backup: {backup_path}
            Time: {timestamp}
            Status: In Progress
            """,
        ),
        "rollback_completed": EmailTemplate(
            subject="[IIS Rollback] Completed - {site_name}",
            body_html="""
            <html>
            <body>
                <h2 style="color: green;">IIS Rollback Completed Successfully</h2>
                <p><strong>Site:</strong> {site_name}</p>
                <p><strong>Backup:</strong> {backup_path}</p>
                <p><strong>Completed:</strong> {timestamp}</p>
                <p><strong>Duration:</strong> {duration}</p>
                <hr>
                <h3>Details:</h3>
                <ul>
                    <li>Files copied: {files_copied}</li>
                    <li>Directories: {dirs_copied}</li>
                    <li>Bytes transferred: {bytes_copied}</li>
                </ul>
            </body>
            </html>
            """,
            body_text="""
            IIS Rollback Completed Successfully
            
            Site: {site_name}
            Backup: {backup_path}
            Completed: {timestamp}
            Duration: {duration}
            
            Details:
            - Files copied: {files_copied}
            - Directories: {dirs_copied}
            - Bytes transferred: {bytes_copied}
            """,
        ),
        "rollback_failed": EmailTemplate(
            subject="[IIS Rollback] FAILED - {site_name}",
            body_html="""
            <html>
            <body>
                <h2 style="color: red;">IIS Rollback Failed</h2>
                <p><strong>Site:</strong> {site_name}</p>
                <p><strong>Backup:</strong> {backup_path}</p>
                <p><strong>Failed at:</strong> {timestamp}</p>
                <hr>
                <h3>Error Details:</h3>
                <pre style="background: #f5f5f5; padding: 10px; border-radius: 5px;">{error_message}</pre>
            </body>
            </html>
            """,
            body_text="""
            IIS Rollback Failed
            
            Site: {site_name}
            Backup: {backup_path}
            Failed at: {timestamp}
            
            Error Details:
            {error_message}
            """,
        ),
    }
    
    def __init__(
        self,
        sender_email: Optional[str] = None,
        app_password: Optional[str] = None,
        recipient_email: Optional[str] = None,
        enabled: Optional[bool] = None,
    ):
        """
        Initialize the Gmail tool.
        
        Args:
            sender_email: Gmail address to send from
            app_password: Gmail app password
            recipient_email: Default recipient email
            enabled: Whether to enable email sending
        """
        settings = get_settings()
        
        self.sender_email = sender_email or settings.gmail.sender_email
        self.app_password = app_password or (
            settings.gmail.app_password.get_secret_value()
            if settings.gmail.app_password
            else None
        )
        self.recipient_email = recipient_email or settings.gmail.recipient_email
        self.enabled = enabled if enabled is not None else settings.gmail.enabled
        
        self.smtp_server = "smtp.gmail.com"
        self.smtp_port = 587
        
        logger.info(f"Gmail Tool initialized (enabled: {self.enabled})")
    
    def send_email(
        self,
        subject: str,
        body: str,
        recipient: Optional[str] = None,
        html: bool = False,
    ) -> EmailResult:
        """
        Send an email via Gmail SMTP.
        
        Args:
            subject: Email subject
            body: Email body
            recipient: Recipient email (uses default if not provided)
            html: Whether body is HTML
            
        Returns:
            EmailResult: Send result
        """
        if not self.enabled:
            logger.warning("Email sending is disabled")
            return EmailResult(
                success=False,
                recipient=recipient or self.recipient_email,
                subject=subject,
                error_message="Email notifications are disabled",
            )
        
        if not self.sender_email or not self.app_password:
            logger.error("Gmail credentials not configured")
            return EmailResult(
                success=False,
                recipient=recipient or self.recipient_email,
                subject=subject,
                error_message="Gmail credentials not configured",
            )
        
        try:
            import smtplib
            from email.utils import formataddr
            
            # Create message
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = formataddr(("IIS Rollback", self.sender_email))
            msg["To"] = recipient or self.recipient_email
            
            # Add body
            if html:
                msg.attach(MIMEText(body, "html"))
            else:
                msg.attach(MIMEText(body, "plain"))
            
            # Connect and send
            with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
                server.starttls()
                server.login(self.sender_email, self.app_password)
                server.send_message(msg)
            
            logger.info(f"Email sent: {subject} -> {msg['To']}")
            
            return EmailResult(
                success=True,
                recipient=msg["To"],
                subject=subject,
            )
            
        except Exception as e:
            logger.error(f"Failed to send email: {e}")
            return EmailResult(
                success=False,
                recipient=recipient or self.recipient_email,
                subject=subject,
                error_message=str(e),
            )
    
    def send_notification(
        self,
        message: str,
        subject: Optional[str] = None,
        template: Optional[str] = None,
        template_vars: Optional[Dict[str, Any]] = None,
        recipient: Optional[str] = None,
    ) -> EmailResult:
        """
        Send a notification email.
        
        Args:
            message: Notification message
            subject: Optional custom subject
            template: Template name to use (rollback_started, rollback_completed, rollback_failed)
            template_vars: Variables for template substitution
            recipient: Optional recipient override
            
        Returns:
            EmailResult: Send result
        """
        template_vars = template_vars or {}
        
        # Use template if provided
        if template and template in self.DEFAULT_TEMPLATES:
            email_template = self.DEFAULT_TEMPLATES[template]
            
            # Format subject with variables
            formatted_subject = email_template.subject.format(**template_vars)
            
            # Format body with variables
            formatted_html = email_template.body_html.format(**template_vars)
            formatted_text = email_template.body_text.format(**template_vars)
            
            return self.send_email(
                subject=formatted_subject,
                body=formatted_html if formatted_html != email_template.body_html else formatted_text,
                recipient=recipient,
                html=formatted_html != email_template.body_html,
            )
        
        # Simple message
        custom_subject = subject or "[IIS Rollback] Notification"
        return self.send_email(
            subject=custom_subject,
            body=message,
            recipient=recipient,
        )
    
    def send_rollback_started(
        self,
        site_name: str,
        backup_path: str,
        timestamp: Optional[str] = None,
        recipient: Optional[str] = None,
    ) -> EmailResult:
        """
        Send notification that rollback has started.
        
        Args:
            site_name: IIS site name
            backup_path: Path to backup being restored
            timestamp: Optional timestamp (auto-generated if not provided)
            recipient: Optional recipient override
            
        Returns:
            EmailResult: Send result
        """
        from datetime import datetime
        
        if not timestamp:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        return self.send_notification(
            template="rollback_started",
            template_vars={
                "site_name": site_name,
                "backup_path": backup_path,
                "timestamp": timestamp,
            },
            recipient=recipient,
        )
    
    def send_rollback_completed(
        self,
        site_name: str,
        backup_path: str,
        duration: str,
        files_copied: int,
        dirs_copied: int,
        bytes_copied: int,
        timestamp: Optional[str] = None,
        recipient: Optional[str] = None,
    ) -> EmailResult:
        """
        Send notification that rollback completed successfully.
        
        Args:
            site_name: IIS site name
            backup_path: Path to backup being restored
            duration: Rollback duration
            files_copied: Number of files copied
            dirs_copied: Number of directories copied
            bytes_copied: Number of bytes transferred
            timestamp: Optional timestamp (auto-generated if not provided)
            recipient: Optional recipient override
            
        Returns:
            EmailResult: Send result
        """
        from datetime import datetime
        
        if not timestamp:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # Format bytes
        def format_bytes(b: int) -> str:
            for unit in ["B", "KB", "MB", "GB", "TB"]:
                if b < 1024:
                    return f"{b:.2f} {unit}"
                b /= 1024
            return f"{b:.2f} PB"
        
        formatted_bytes = format_bytes(bytes_copied)
        
        return self.send_notification(
            template="rollback_completed",
            template_vars={
                "site_name": site_name,
                "backup_path": backup_path,
                "timestamp": timestamp,
                "duration": duration,
                "files_copied": files_copied,
                "dirs_copied": dirs_copied,
                "bytes_copied": formatted_bytes,
            },
            recipient=recipient,
        )
    
    def send_rollback_failed(
        self,
        site_name: str,
        backup_path: str,
        error_message: str,
        timestamp: Optional[str] = None,
        recipient: Optional[str] = None,
    ) -> EmailResult:
        """
        Send notification that rollback failed.
        
        Args:
            site_name: IIS site name
            backup_path: Path to backup being restored
            error_message: Error details
            timestamp: Optional timestamp (auto-generated if not provided)
            recipient: Optional recipient override
            
        Returns:
            EmailResult: Send result
        """
        from datetime import datetime
        
        if not timestamp:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        return self.send_notification(
            template="rollback_failed",
            template_vars={
                "site_name": site_name,
                "backup_path": backup_path,
                "timestamp": timestamp,
                "error_message": error_message,
            },
            recipient=recipient,
        )
    
    def test_connection(self) -> Dict[str, Any]:
        """
        Test Gmail connection and configuration.
        
        Returns:
            Dict with test results
        """
        result = {
            "configured": False,
            "connection_ok": False,
            "error": None,
        }
        
        try:
            # Check if configured
            if not self.sender_email or not self.app_password:
                result["error"] = "Gmail credentials not configured"
                return result
            
            result["configured"] = True
            
            # Test connection
            import smtplib
            
            with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
                server.starttls()
                server.login(self.sender_email, self.app_password)
                result["connection_ok"] = True
            
            logger.info("Gmail connection test passed")
            
        except Exception as e:
            result["error"] = str(e)
        
        return result


def create_gmail_tool() -> GmailTool:
    """
    Factory function to create Gmail tool from settings.
    
    Returns:
        GmailTool: Configured Gmail tool instance
    """
    return GmailTool()
