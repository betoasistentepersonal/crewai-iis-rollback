"""
CrewAI IIS Rollback - IIS Tool

This module provides IIS operations using appcmd.exe via PowerShell.
"""

import logging
from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from src.tools.ssh_tool import SSHTool, SSHResult

logger = logging.getLogger(__name__)


class SiteState(str, Enum):
    """IIS Site states."""
    
    STARTED = "Started"
    STOPPED = "Stopped"
    STARTING = "Starting"
    STOPPING = "Stopping"
    UNKNOWN = "Unknown"


class IISSiteInfo(BaseModel):
    """Information about an IIS site."""
    
    name: str = Field(..., description="Site name")
    id: str = Field(..., description="Site ID")
    state: SiteState = Field(..., description="Site state")
    physical_path: str = Field(..., description="Physical path")
    bindings: str = Field(..., description="Binding information")
    app_pool: str = Field(..., description="Application pool name")


class IISTool:
    """
    IIS Tool for managing Windows IIS websites and application pools.
    
    This class provides methods to:
    - Start/stop sites
    - Get site information
    - List sites
    - Get appcmd path
    
    Example:
        ```python
        iis = IISTool(ssh_tool)
        iis.stop_site("MyWebsite")
        iis.start_site("MyWebsite")
        ```
    """
    
    def __init__(self, ssh_tool: SSHTool):
        """
        Initialize the IIS tool.
        
        Args:
            ssh_tool: Connected SSH tool instance
        """
        self.ssh = ssh_tool
        self._appcmd_path: Optional[str] = None
        
        logger.info("IIS Tool initialized")
    
    def _get_appcmd(self) -> str:
        """
        Get the path to appcmd.exe.
        
        Returns:
            str: Path to appcmd.exe
        """
        if self._appcmd_path:
            return self._appcmd_path
        
        # Try common locations for appcmd.exe
        locations = [
            "%windir%\\system32\\inetsrv\\appcmd.exe",
            "C:\\Windows\\system32\\inetsrv\\appcmd.exe",
        ]
        
        for location in locations:
            result = self.ssh.exec_command(
                f"if exist \"{location}\" echo {location}",
                powershell=False,
            )
            if result.success and location in result.stdout:
                self._appcmd_path = location
                return location
        
        # Default to standard location
        self._appcmd_path = "%windir%\\system32\\inetsrv\\appcmd.exe"
        return self._appcmd_path
    
    def list_sites(self) -> List[IISSiteInfo]:
        """
        List all IIS sites.
        
        Returns:
            List[IISSiteInfo]: List of site information
        """
        appcmd = self._get_appcmd()
        
        result = self.ssh.exec_powershell(
            f"& '{appcmd}' list sites /text:*"
        )
        
        if not result.success:
            logger.error(f"Failed to list sites: {result.stderr}")
            return []
        
        sites = []
        # Parse output - appcmd outputs sites separated by blank lines
        site_blocks = result.stdout.strip().split("\n\n")
        
        for block in site_blocks:
            if not block.strip():
                continue
            
            site_info = self._parse_site_output(block)
            if site_info:
                sites.append(site_info)
        
        logger.info(f"Found {len(sites)} IIS sites")
        return sites
    
    def get_site(self, site_name: str) -> Optional[IISSiteInfo]:
        """
        Get information about a specific IIS site.
        
        Args:
            site_name: Name of the site
            
        Returns:
            Optional[IISSiteInfo]: Site information or None if not found
        """
        appcmd = self._get_appcmd()
        
        result = self.ssh.exec_powershell(
            f"& '{appcmd}' list site \"{site_name}\" /text:*"
        )
        
        if not result.success:
            logger.error(f"Failed to get site {site_name}: {result.stderr}")
            return None
        
        if not result.stdout.strip():
            logger.warning(f"Site {site_name} not found")
            return None
        
        site_info = self._parse_site_output(result.stdout.strip())
        return site_info
    
    def get_site_state(self, site_name: str) -> SiteState:
        """
        Get the current state of an IIS site.
        
        Args:
            site_name: Name of the site
            
        Returns:
            SiteState: Current site state
        """
        appcmd = self._get_appcmd()
        
        result = self.ssh.exec_powershell(
            f"& '{appcmd}' list site \"{site_name}\" /text:state"
        )
        
        if not result.success:
            logger.error(f"Failed to get site state: {result.stderr}")
            return SiteState.UNKNOWN
        
        state_str = result.stdout.strip().lower()
        
        if "started" in state_str:
            return SiteState.STARTED
        elif "stopped" in state_str:
            return SiteState.STOPPED
        elif "starting" in state_str:
            return SiteState.STARTING
        elif "stopping" in state_str:
            return SiteState.STOPPING
        else:
            return SiteState.UNKNOWN
    
    def stop_site(self, site_name: str, timeout: int = 60) -> bool:
        """
        Stop an IIS site.
        
        Args:
            site_name: Name of the site to stop
            timeout: Timeout in seconds
            
        Returns:
            bool: True if successful, False otherwise
        """
        appcmd = self._get_appcmd()
        
        # Check if site is already stopped
        current_state = self.get_site_state(site_name)
        if current_state == SiteState.STOPPED:
            logger.info(f"Site {site_name} is already stopped")
            return True
        
        logger.info(f"Stopping IIS site: {site_name}")
        
        result = self.ssh.exec_powershell(
            f"& '{appcmd}' stop site \"{site_name}\"",
            timeout=timeout,
        )
        
        if not result.success:
            logger.error(f"Failed to stop site: {result.stderr}")
            return False
        
        # Wait for site to be fully stopped
        for i in range(10):
            state = self.get_site_state(site_name)
            if state == SiteState.STOPPED:
                logger.success = True
                logger.info(f"Site {site_name} stopped successfully")
                return True
            import time
            time.sleep(1)
        
        logger.warning(f"Site {site_name} may not be fully stopped")
        return self.get_site_state(site_name) == SiteState.STOPPED
    
    def start_site(self, site_name: str, timeout: int = 60) -> bool:
        """
        Start an IIS site.
        
        Args:
            site_name: Name of the site to start
            timeout: Timeout in seconds
            
        Returns:
            bool: True if successful, False otherwise
        """
        appcmd = self._get_appcmd()
        
        # Check if site is already started
        current_state = self.get_site_state(site_name)
        if current_state == SiteState.STARTED:
            logger.info(f"Site {site_name} is already started")
            return True
        
        logger.info(f"Starting IIS site: {site_name}")
        
        result = self.ssh.exec_powershell(
            f"& '{appcmd}' start site \"{site_name}\"",
            timeout=timeout,
        )
        
        if not result.success:
            logger.error(f"Failed to start site: {result.stderr}")
            return False
        
        # Wait for site to be fully started
        for i in range(10):
            state = self.get_site_state(site_name)
            if state == SiteState.STARTED:
                logger.success = True
                logger.info(f"Site {site_name} started successfully")
                return True
            import time
            time.sleep(1)
        
        logger.warning(f"Site {site_name} may not be fully started")
        return self.get_site_state(site_name) == SiteState.STARTED
    
    def restart_site(self, site_name: str, timeout: int = 120) -> bool:
        """
        Restart an IIS site (stop then start).
        
        Args:
            site_name: Name of the site to restart
            timeout: Timeout in seconds
            
        Returns:
            bool: True if successful, False otherwise
        """
        logger.info(f"Restarting IIS site: {site_name}")
        
        # Stop the site
        if not self.stop_site(site_name, timeout=timeout // 2):
            return False
        
        # Brief pause
        import time
        time.sleep(2)
        
        # Start the site
        return self.start_site(site_name, timeout=timeout // 2)
    
    def get_app_pool_state(self, app_pool_name: str) -> SiteState:
        """
        Get the state of an application pool.
        
        Args:
            app_pool_name: Name of the application pool
            
        Returns:
            SiteState: Current app pool state
        """
        appcmd = self._get_appcmd()
        
        result = self.ssh.exec_powershell(
            f"& '{appcmd}' list apppool \"{app_pool_name}\" /text:state"
        )
        
        if not result.success:
            return SiteState.UNKNOWN
        
        state_str = result.stdout.strip().lower()
        
        if "started" in state_str:
            return SiteState.STARTED
        elif "stopped" in state_str:
            return SiteState.STOPPED
        else:
            return SiteState.UNKNOWN
    
    def stop_app_pool(self, app_pool_name: str, timeout: int = 60) -> bool:
        """
        Stop an application pool.
        
        Args:
            app_pool_name: Name of the app pool
            timeout: Timeout in seconds
            
        Returns:
            bool: True if successful
        """
        appcmd = self._get_appcmd()
        
        current_state = self.get_app_pool_state(app_pool_name)
        if current_state == SiteState.STOPPED:
            logger.info(f"App pool {app_pool_name} is already stopped")
            return True
        
        logger.info(f"Stopping app pool: {app_pool_name}")
        
        result = self.ssh.exec_powershell(
            f"& '{appcmd}' stop apppool \"{app_pool_name}\"",
            timeout=timeout,
        )
        
        if not result.success:
            logger.error(f"Failed to stop app pool: {result.stderr}")
            return False
        
        return self.get_app_pool_state(app_pool_name) == SiteState.STOPPED
    
    def start_app_pool(self, app_pool_name: str, timeout: int = 60) -> bool:
        """
        Start an application pool.
        
        Args:
            app_pool_name: Name of the app pool
            timeout: Timeout in seconds
            
        Returns:
            bool: True if successful
        """
        appcmd = self._get_appcmd()
        
        current_state = self.get_app_pool_state(app_pool_name)
        if current_state == SiteState.STARTED:
            logger.info(f"App pool {app_pool_name} is already started")
            return True
        
        logger.info(f"Starting app pool: {app_pool_name}")
        
        result = self.ssh.exec_powershell(
            f"& '{appcmd}' start apppool \"{app_pool_name}\"",
            timeout=timeout,
        )
        
        if not result.success:
            logger.error(f"Failed to start app pool: {result.stderr}")
            return False
        
        return self.get_app_pool_state(app_pool_name) == SiteState.STARTED
    
    def _parse_site_output(self, output: str) -> Optional[IISSiteInfo]:
        """
        Parse appcmd site output.
        
        Args:
            output: Raw output from appcmd
            
        Returns:
            Optional[IISSiteInfo]: Parsed site info or None
        """
        try:
            # Parse key-value pairs from output
            info = {}
            lines = output.strip().split("\n")
            
            for line in lines:
                if ":" in line:
                    key, value = line.split(":", 1)
                    info[key.strip().lower()] = value.strip()
            
            if not info.get("SITE"):
                return None
            
            # Determine state
            state_str = info.get("state", "").lower()
            if "started" in state_str:
                state = SiteState.STARTED
            elif "stopped" in state_str:
                state = SiteState.STOPPED
            else:
                state = SiteState.UNKNOWN
            
            return IISSiteInfo(
                name=info.get("SITE", ""),
                id=info.get("id", ""),
                state=state,
                physical_path=info.get("physicalPath", ""),
                bindings=info.get("bindings", ""),
                app_pool=info.get("appPool", ""),
            )
            
        except Exception as e:
            logger.error(f"Error parsing site output: {e}")
            return None
    
    def test_iis_connection(self) -> Dict[str, Any]:
        """
        Test IIS connectivity and configuration.
        
        Returns:
            Dict with test results
        """
        results = {
            "iis_available": False,
            "appcmd_path": None,
            "sites_count": 0,
            "error": None,
        }
        
        try:
            # Check if appcmd exists
            appcmd = self._get_appcmd()
            results["appcmd_path"] = appcmd
            
            # Test appcmd
            result = self.ssh.exec_powershell(
                f"& '{appcmd}' list site /text:name"
            )
            
            if result.success:
                sites = [s.strip() for s in result.stdout.strip().split("\n") if s.strip()]
                results["sites_count"] = len(sites)
                results["iis_available"] = True
                logger.info(f"IIS test passed: {len(sites)} sites found")
            else:
                results["error"] = result.stderr
                
        except Exception as e:
            results["error"] = str(e)
        
        return results
