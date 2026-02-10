"""
CrewAI IIS Rollback - SSH Tool

This module provides SSH connectivity to Windows Server using Paramiko,
mimicking the Node.js ssh2 library style for consistency.
"""

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional, Union

import paramiko
from paramiko import SSHClient, AutoAddPolicy
from pydantic import BaseModel, Field

from src.config.settings import get_settings

logger = logging.getLogger(__name__)


class SSHResult(BaseModel):
    """Result of an SSH command execution."""
    
    success: bool = Field(..., description="Whether the command succeeded")
    stdout: str = Field(default="", description="Standard output")
    stderr: str = Field(default="", description="Standard error")
    exit_code: int = Field(default=-1, description="Exit code")
    command: str = Field(..., description="The executed command")
    duration_ms: int = Field(default=0, description="Execution time in milliseconds")


class SSHTool:
    """
    SSH Tool for connecting to Windows Server and executing commands.
    
    This class provides SSH connectivity using Paramiko, with a design
    inspired by the Node.js ssh2 library for familiarity.
    
    Example:
        ```python
        ssh = SSHTool(host="192.168.1.100", username="admin", password="secret")
        ssh.connect()
        result = ssh.exec_command("powershell -Command 'Get-Service'")
        ssh.disconnect()
        ```
    """
    
    def __init__(
        self,
        host: Optional[str] = None,
        port: Optional[int] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        key_path: Optional[Union[str, Path]] = None,
        timeout: Optional[int] = None,
    ):
        """
        Initialize the SSH tool.
        
        Args:
            host: Server hostname or IP address
            port: SSH port (default: 22)
            username: SSH username
            password: SSH password (optional if using key)
            key_path: Path to private key file (optional)
            timeout: Connection timeout in seconds
        """
        settings = get_settings()
        
        self.host = host or settings.ssh.host
        self.port = port or settings.ssh.port
        self.username = username or settings.ssh.username
        self.password = password or (settings.ssh.password.get_secret_value() if settings.ssh.password else None)
        self.key_path = Path(key_path) if key_path else settings.ssh.key_path
        self.timeout = timeout or settings.ssh.timeout
        
        self.client: Optional[SSHClient] = None
        self.connected = False
        
        logger.info(f"SSH Tool initialized for {self.username}@{self.host}:{self.port}")
    
    def connect(self) -> bool:
        """
        Establish SSH connection to the Windows Server.
        
        Returns:
            bool: True if connection successful, False otherwise
            
        Raises:
            SSHConnectionError: If connection fails
        """
        if self.connected:
            logger.warning("Already connected, disconnecting first")
            self.disconnect()
        
        try:
            logger.info(f"Connecting to {self.host}:{self.port}...")
            
            # Create SSH client
            self.client = SSHClient()
            
            # Set host key policy (for known hosts)
            self.client.set_missing_host_key_policy(AutoAddPolicy())
            
            # Build connection parameters
            connect_params: Dict[str, Any] = {
                "hostname": self.host,
                "port": self.port,
                "username": self.username,
                "timeout": self.timeout,
                "banner_timeout": 30,
                "auth_timeout": 30,
            }
            
            # Add authentication method
            if self.key_path and self.key_path.exists():
                logger.info(f"Using key authentication: {self.key_path}")
                key = paramiko.RSAKey.from_private_key_file(str(self.key_path))
                connect_params["pkey"] = key
            elif self.password:
                logger.info("Using password authentication")
                connect_params["password"] = self.password
            else:
                raise ValueError("No authentication method provided (password or key)")
            
            # Connect
            self.client.connect(**connect_params)
            self.connected = True
            
            logger.success = True
            logger.info(f"Successfully connected to {self.host}")
            
            return True
            
        except paramiko.AuthenticationException as e:
            logger.error(f"Authentication failed: {e}")
            raise SSHConnectionError(f"Authentication failed: {e}")
        except paramiko.SSHException as e:
            logger.error(f"SSH error: {e}")
            raise SSHConnectionError(f"SSH error: {e}")
        except Exception as e:
            logger.error(f"Connection failed: {e}")
            raise SSHConnectionError(f"Connection failed: {e}")
    
    def exec_command(
        self,
        command: str,
        timeout: Optional[int] = None,
        powershell: bool = True,
    ) -> SSHResult:
        """
        Execute a command on the remote server.
        
        Args:
            command: Command to execute
            timeout: Command timeout in seconds (default: from settings)
            powershell: Wrap command in PowerShell (default: True)
            
        Returns:
            SSHResult: Command execution result
        """
        if not self.connected or not self.client:
            raise SSHConnectionError("Not connected. Call connect() first.")
        
        import time
        
        start_time = time.time()
        
        try:
            # Wrap in PowerShell if requested
            if powershell:
                full_command = f'powershell -Command "{command}"'
            else:
                full_command = command
            
            logger.info(f"Executing: {full_command}")
            
            # Execute command
            stdin, stdout, stderr = self.client.exec_command(
                full_command,
                timeout=timeout or self.timeout,
            )
            
            # Read output
            stdout_text = stdout.read().decode("utf-8", errors="replace")
            stderr_text = stderr.read().decode("utf-8", errors="replace")
            exit_code = stdout.channel.recv_exit_code()
            
            duration_ms = int((time.time() - start_time) * 1000)
            
            result = SSHResult(
                success=exit_code == 0,
                stdout=stdout_text,
                stderr=stderr_text,
                exit_code=exit_code,
                command=full_command,
                duration_ms=duration_ms,
            )
            
            if result.success:
                logger.info(f"Command completed in {duration_ms}ms")
            else:
                logger.warning(f"Command failed (exit code {exit_code}): {stderr_text}")
            
            return result
            
        except paramiko.SSHException as e:
            logger.error(f"Command execution failed: {e}")
            return SSHResult(
                success=False,
                stderr=str(e),
                exit_code=-1,
                command=command,
                duration_ms=int((time.time() - start_time) * 1000),
            )
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
            return SSHResult(
                success=False,
                stderr=str(e),
                exit_code=-1,
                command=command,
                duration_ms=int((time.time() - start_time) * 1000),
            )
    
    def exec_powershell(self, script: str, timeout: Optional[int] = None) -> SSHResult:
        """
        Execute a PowerShell script on the remote server.
        
        Args:
            script: PowerShell script to execute
            timeout: Command timeout in seconds
            
        Returns:
            SSHResult: Command execution result
        """
        return self.exec_command(script, timeout=timeout, powershell=True)
    
    def disconnect(self) -> None:
        """
        Close the SSH connection.
        
        Returns:
            None
        """
        if self.client:
            try:
                self.client.close()
                logger.info("SSH connection closed")
            except Exception as e:
                logger.warning(f"Error closing connection: {e}")
            finally:
                self.client = None
                self.connected = False
    
    def __enter__(self) -> "SSHTool":
        """Context manager entry."""
        self.connect()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """Context manager exit."""
        self.disconnect()
    
    def is_connected(self) -> bool:
        """
        Check if SSH connection is active.
        
        Returns:
            bool: True if connected, False otherwise
        """
        return self.connected and self.client is not None
    
    def test_connection(self) -> Dict[str, Any]:
        """
        Test the SSH connection with basic commands.
        
        Returns:
            Dict containing connection test results
        """
        results = {
            "connected": False,
            "hostname": None,
            "os_version": None,
            "powershell_version": None,
            "error": None,
        }
        
        try:
            # Test basic connectivity
            hostname_result = self.exec_command("hostname", powershell=False)
            if hostname_result.success:
                results["hostname"] = hostname_result.stdout.strip()
            
            # Get OS version
            os_result = self.exec_command(
                "[System.Environment]::OSVersion.VersionString",
                powershell=True,
            )
            if os_result.success:
                results["os_version"] = os_result.stdout.strip()
            
            # Get PowerShell version
            ps_result = self.exec_command(
                "$PSVersionTable.PSVersion.ToString()",
                powershell=True,
            )
            if ps_result.success:
                results["powershell_version"] = ps_result.stdout.strip()
            
            results["connected"] = True
            
        except Exception as e:
            results["error"] = str(e)
        
        return results


class SSHConnectionError(Exception):
    """Exception raised for SSH connection errors."""
    pass


@dataclass
class SSHConnectionConfig:
    """SSH connection configuration dataclass."""
    
    host: str
    port: int = 22
    username: str
    password: Optional[str] = None
    key_path: Optional[str] = None
    timeout: int = 30
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "host": self.host,
            "port": self.port,
            "username": self.username,
            "password": "***" if self.password else None,
            "key_path": self.key_path,
            "timeout": self.timeout,
        }
