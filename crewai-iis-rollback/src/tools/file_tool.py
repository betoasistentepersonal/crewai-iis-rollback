"""
CrewAI IIS Rollback - File Tool

This module provides file operations using robocopy and PowerShell for Windows Server.
"""

import logging
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

from pydantic import BaseModel, Field

from src.tools.ssh_tool import SSHTool, SSHResult

logger = logging.getLogger(__name__)


class FileOperationResult(BaseModel):
    """Result of a file operation."""
    
    success: bool = Field(..., description="Whether the operation succeeded")
    source: str = Field(..., description="Source path")
    destination: str = Field(..., description="Destination path")
    files_copied: int = Field(default=0, description="Number of files copied")
    directories_copied: int = Field(default=0, description="Number of directories copied")
    bytes_copied: int = Field(default=0, description="Number of bytes copied")
    error_message: Optional[str] = Field(default=None, description="Error message if failed")


class FileTool:
    """
    File Tool for managing files on Windows Server.
    
    This class provides methods for:
    - Copying files/directories with robocopy
    - Deleting files and directories
    - Creating directories
    - Checking file/directory existence
    - ZIP extraction using PowerShell
    
    Example:
        ```python
        file_tool = FileTool(ssh_tool)
        file_tool.robocopy("C:\\Backups", "C:\\inetpub\\wwwroot")
        file_tool.delete_directory("C:\\Temp\\old_files")
        ```
    """
    
    def __init__(self, ssh_tool: SSHTool):
        """
        Initialize the file tool.
        
        Args:
            ssh_tool: Connected SSH tool instance
        """
        self.ssh = ssh_tool
        self._robocopy_base_cmd = "robocopy"
        
        logger.info("File Tool initialized")
    
    def robocopy(
        self,
        source: str,
        destination: str,
        options: Optional[Dict[str, Any]] = None,
        timeout: int = 300,
    ) -> FileOperationResult:
        """
        Copy files/directories using robocopy.
        
        Args:
            source: Source path
            destination: Destination path
            options: Robocopy options (see below)
            timeout: Timeout in seconds
            
        Returns:
            FileOperationResult: Operation result
            
        Options:
            - mirror: Mirror directories (/MIR)
            - purge: Delete files not in source (/PURGE)
            - copy_subdirs: Copy subdirectories (/E)
            - copy_subdirs_empty: Copy subdirs excluding empty (/S)
            - overwrite: Overwrite existing files (/Y)
            - no_copy: Just list files (/L)
            - retries: Number of retries (/R:n)
            - wait: Wait between retries (/W:n)
        """
        default_options = {
            "copy_subdirs": True,
            "overwrite": True,
            "retries": 3,
            "wait": 5,
        }
        
        if options:
            default_options.update(options)
        
        options = default_options
        
        logger.info(f"Robocopy from {source} to {destination}")
        
        # Build robocopy command
        cmd_parts = [self._robocopy_base_cmd]
        
        # Source and destination
        cmd_parts.append(f'"{source}"')
        cmd_parts.append(f'"{destination}"')
        
        # Files to copy (use *.* for all files)
        cmd_parts.append("*.*")
        
        # Copy options
        copy_flags = []
        
        if options.get("copy_subdirs"):
            copy_flags.append("/E")  # Copy subdirs including empty
        elif options.get("copy_subdirs_empty"):
            copy_flags.append("/S")  # Copy subdirs excluding empty
        
        if options.get("purge"):
            copy_flags.append("/PURGE")  # Delete dest files not in source
        
        if options.get("mirror"):
            copy_flags.append("/MIR")  # Mirror (implies /PURGE)
        
        if copy_flags:
            cmd_parts.append(" ".join(copy_flags))
        
        # Additional options
        if options.get("no_copy"):
            cmd_parts.append("/L")  # List only, don't copy
        
        if options.get("overwrite"):
            cmd_parts.append("/Y")  # Suppress overwrite prompt
        
        # Retry options
        retries = options.get("retries", 3)
        wait = options.get("wait", 5)
        cmd_parts.append(f"/R:{retries}")
        cmd_parts.append(f"/W:{wait}")
        
        # Create destination directory if needed
        self._ensure_directory(destination)
        
        # Execute command
        result = self.ssh.exec_command(
            " ".join(cmd_parts),
            timeout=timeout,
            powershell=False,
        )
        
        # Parse robocopy output
        files_copied = 0
        directories_copied = 0
        bytes_copied = 0
        
        if result.success:
            # Parse summary lines from robocopy output
            lines = result.stdout.split("\n")
            for line in lines:
                line = line.strip()
                if line.startswith("        ") and ":" in line:
                    try:
                        parts = line.strip().split(":")
                        value = parts[-1].strip()
                        if "copied" in line.lower() and "files" in line.lower():
                            files_copied = int(value) if value.isdigit() else 0
                        elif "copied" in line.lower() and "dirs" in line.lower():
                            directories_copied = int(value) if value.isdigit() else 0
                        elif "bytes" in line.lower() and "copied" in line.lower():
                            bytes_copied = int(value.replace(",", "")) if value.replace(",", "").isdigit() else 0
                    except (ValueError, IndexError):
                        pass
            
            logger.info(
                f"Robocopy completed: {files_copied} files, "
                f"{directories_copied} dirs, {bytes_copied} bytes"
            )
        
        return FileOperationResult(
            success=result.success,
            source=source,
            destination=destination,
            files_copied=files_copied,
            directories_copied=directories_copied,
            bytes_copied=bytes_copied,
            error_message=result.stderr if not result.success else None,
        )
    
    def copy_directory(
        self,
        source: str,
        destination: str,
        timeout: int = 300,
    ) -> FileOperationResult:
        """
        Copy a directory and its contents.
        
        Args:
            source: Source directory path
            destination: Destination directory path
            timeout: Timeout in seconds
            
        Returns:
            FileOperationResult: Operation result
        """
        return self.robocopy(
            source=source,
            destination=destination,
            options={"copy_subdirs": True, "overwrite": True},
            timeout=timeout,
        )
    
    def mirror_directory(
        self,
        source: str,
        destination: str,
        timeout: int = 300,
    ) -> FileOperationResult:
        """
        Mirror source directory to destination (delete extra files).
        
        Args:
            source: Source directory path
            destination: Destination directory path
            timeout: Timeout in seconds
            
        Returns:
            FileOperationResult: Operation result
        """
        return self.robocopy(
            source=source,
            destination=destination,
            options={"mirror": True, "overwrite": True},
            timeout=timeout,
        )
    
    def delete_directory(self, path: str, timeout: int = 60) -> bool:
        """
        Delete a directory and its contents.
        
        Args:
            path: Directory path to delete
            timeout: Timeout in seconds
            
        Returns:
            bool: True if successful
        """
        logger.info(f"Deleting directory: {path}")
        
        # Use PowerShell Remove-Item with -Recurse -Force
        result = self.ssh.exec_powershell(
            f'Remove-Item -Path "{path}" -Recurse -Force -ErrorAction Stop',
            timeout=timeout,
        )
        
        if not result.success:
            logger.error(f"Failed to delete directory: {result.stderr}")
            return False
        
        logger.info(f"Directory deleted: {path}")
        return True
    
    def delete_files_in_directory(self, path: str, timeout: int = 60) -> bool:
        """
        Delete all files in a directory (keep subdirectories).
        
        Args:
            path: Directory path
            timeout: Timeout in seconds
            
        Returns:
            bool: True if successful
        """
        logger.info(f"Deleting files in directory: {path}")
        
        result = self.ssh.exec_powershell(
            f'Get-ChildItem -Path "{path}" -File | Remove-Item -Force -ErrorAction Stop',
            timeout=timeout,
        )
        
        if not result.success:
            logger.error(f"Failed to delete files: {result.stderr}")
            return False
        
        return True
    
    def delete_content_keep_root(self, path: str, timeout: int = 60) -> bool:
        """
        Delete all content in a directory but keep the directory itself.
        
        This is used before copying backup content to the site root.
        
        Args:
            path: Directory path
            timeout: Timeout in seconds
            
        Returns:
            bool: True if successful
        """
        logger.info(f"Deleting content in (keeping root): {path}")
        
        # Delete all items except the root directory
        result = self.ssh.exec_powershell(
            f'Get-ChildItem -Path "{path}" -Recurse | '
            f'Where-Object {{ $_.FullName -ne "{path}" }} | '
            f'Remove-Item -Recurse -Force -ErrorAction Stop',
            timeout=timeout,
        )
        
        if not result.success:
            logger.error(f"Failed to delete content: {result.stderr}")
            return False
        
        return True
    
    def create_directory(self, path: str, timeout: int = 30) -> bool:
        """
        Create a directory if it doesn't exist.
        
        Args:
            path: Directory path to create
            timeout: Timeout in seconds
            
        Returns:
            bool: True if successful or already exists
        """
        result = self.ssh.exec_powershell(
            f'New-Item -Path "{path}" -ItemType Directory -Force',
            timeout=timeout,
        )
        
        if not result.success:
            logger.error(f"Failed to create directory: {result.stderr}")
            return False
        
        return True
    
    def directory_exists(self, path: str) -> bool:
        """
        Check if a directory exists.
        
        Args:
            path: Directory path
            
        Returns:
            bool: True if exists
        """
        result = self.ssh.exec_powershell(
            f'Test-Path -Path "{path}" -PathType Container',
            powershell=False,
        )
        
        return result.success and result.stdout.strip().lower() == "true"
    
    def file_exists(self, path: str) -> bool:
        """
        Check if a file exists.
        
        Args:
            path: File path
            
        Returns:
            bool: True if exists
        """
        result = self.ssh.exec_powershell(
            f'Test-Path -Path "{path}" -PathType Leaf',
            powershell=False,
        )
        
        return result.success and result.stdout.strip().lower() == "true"
    
    def is_zip_file(self, path: str) -> bool:
        """
        Check if a file is a ZIP archive.
        
        Args:
            path: File path to check
            
        Returns:
            bool: True if ZIP file
        """
        if not self.file_exists(path):
            return False
        
        # Check extension first
        if path.lower().endswith(".zip"):
            return True
        
        # Check file signature
        result = self.ssh.exec_powershell(
            f'(Get-Content -Path "{path}" -Encoding Byte -TotalCount 4 | '
            f'ForEach-Object {{ $_.ToString("X2") }}) -join ""',
        )
        
        if result.success:
            signature = result.stdout.strip().upper()
            # ZIP signature: 50 4B 03 04
            return "504B0304" in signature
        
        return False
    
    def extract_zip(
        self,
        zip_path: str,
        destination: str,
        timeout: int = 300,
    ) -> bool:
        """
        Extract a ZIP archive using PowerShell Expand-Archive.
        
        Args:
            zip_path: Path to ZIP file
            destination: Destination directory
            timeout: Timeout in seconds
            
        Returns:
            bool: True if successful
        """
        logger.info(f"Extracting ZIP: {zip_path} -> {destination}")
        
        # Create destination directory
        self._ensure_directory(destination)
        
        # Use PowerShell Expand-Archive
        result = self.ssh.exec_powershell(
            f'Expand-Archive -Path "{zip_path}" -DestinationPath "{destination}" -Force',
            timeout=timeout,
        )
        
        if not result.success:
            logger.error(f"Failed to extract ZIP: {result.stderr}")
            return False
        
        logger.info(f"ZIP extracted successfully: {destination}")
        return True
    
    def _ensure_directory(self, path: str) -> None:
        """
        Ensure directory exists on remote server.
        
        Args:
            path: Directory path
        """
        self.ssh.exec_powershell(
            f'New-Item -Path "{path}" -ItemType Directory -Force -ErrorAction SilentlyContinue',
        )
    
    def get_directory_size(self, path: str) -> Optional[int]:
        """
        Get the size of a directory in bytes.
        
        Args:
            path: Directory path
            
        Returns:
            Optional[int]: Size in bytes or None if failed
        """
        result = self.ssh.exec_powershell(
            f'(Get-ChildItem -Path "{path}" -Recurse -File | '
            f'Measure-Object -Property Length -Sum).Sum',
        )
        
        if result.success and result.stdout.strip():
            try:
                return int(result.stdout.strip())
            except ValueError:
                pass
        
        return None
    
    def list_directory(self, path: str) -> List[str]:
        """
        List contents of a directory.
        
        Args:
            path: Directory path
            
        Returns:
            List[str]: List of item names
        """
        result = self.ssh.exec_powershell(
            f'Get-ChildItem -Path "{path}" | ForEach-Object {{ $_.Name }}'
        )
        
        if result.success:
            return [name.strip() for name in result.stdout.strip().split("\n") if name.strip()]
        
        return []
    
    def read_file(self, path: str, max_lines: int = 100) -> Optional[str]:
        """
        Read content of a file.
        
        Args:
            path: File path
            max_lines: Maximum lines to read
            
        Returns:
            Optional[str]: File content or None if failed
        """
        result = self.ssh.exec_powershell(
            f'Get-Content -Path "{path}" -Tail {max_lines}'
        )
        
        if result.success:
            return result.stdout
        
        return None
    
    def write_file(self, path: str, content: str, timeout: int = 30) -> bool:
        """
        Write content to a file.
        
        Args:
            path: File path
            content: Content to write
            timeout: Timeout in seconds
            
        Returns:
            bool: True if successful
        """
        # Escape special characters for PowerShell
        escaped_content = content.replace("`", "``").replace('"', '`"')
        
        result = self.ssh.exec_powershell(
            f'Set-Content -Path "{path}" -Value "{escaped_content}" -Encoding UTF8',
            timeout=timeout,
        )
        
        return result.success
    
    def get_file_hash(self, path: str) -> Optional[str]:
        """
        Get MD5 hash of a file.
        
        Args:
            path: File path
            
        Returns:
            Optional[str]: MD5 hash or None if failed
        """
        result = self.ssh.exec_powershell(
            f'(Get-FileHash -Path "{path}" -Algorithm MD5).Hash'
        )
        
        if result.success:
            return result.stdout.strip().lower()
        
        return None
    
    def test_remote_path(self, path: str) -> Dict[str, Any]:
        """
        Test if a path exists and get information.
        
        Args:
            path: Path to test
            
        Returns:
            Dict with path information
        """
        result = {
            "exists": False,
            "is_directory": False,
            "is_file": False,
            "size": None,
            "error": None,
        }
        
        try:
            # Check existence
            check = self.ssh.exec_powershell(
                f'Test-Path -Path "{path}"'
            )
            
            if check.success and check.stdout.strip().lower() == "true":
                result["exists"] = True
                
                # Check if directory or file
                type_check = self.ssh.exec_powershell(
                    f'if ((Get-Item "{path}") -is [System.IO.DirectoryInfo]) {{ "dir" }} else {{ "file" }}'
                )
                
                if type_check.success:
                    if "dir" in type_check.stdout.lower():
                        result["is_directory"] = True
                        result["size"] = self.get_directory_size(path)
                    else:
                        result["is_file"] = True
            else:
                result["error"] = "Path does not exist"
                
        except Exception as e:
            result["error"] = str(e)
        
        return result
