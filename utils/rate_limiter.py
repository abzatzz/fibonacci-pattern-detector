"""
Fiba Tracker - Rate Limiter

Rate limiter and IP whitelist for protecting WebSocket and REST API endpoints.
"""

import time
import logging
import os
from typing import Dict, Optional
from collections import defaultdict
from datetime import datetime


class RateLimiter:
    """Token bucket rate limiter with per-IP tracking"""

    def __init__(
            self,
            max_requests: int = 100,
            window_seconds: int = 60,
            logger: Optional[logging.Logger] = None,
            cleanup_interval: int = 300
    ):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.logger = logger or logging.getLogger(__name__)
        self.cleanup_interval = cleanup_interval

        self._requests: Dict[str, list] = defaultdict(list)
        self._last_cleanup = time.time()

        self.logger.info(
            f"RateLimiter initialized: {max_requests} requests per {window_seconds}s"
        )

    def is_allowed(self, client_ip: str) -> bool:
        """Check if request from IP is allowed"""
        now = time.time()

        if now - self._last_cleanup > self.cleanup_interval:
            self._cleanup_old_entries(now)

        request_times = self._requests[client_ip]
        cutoff = now - self.window_seconds
        request_times[:] = [t for t in request_times if t > cutoff]

        if len(request_times) >= self.max_requests:
            self.logger.warning(
                f"Rate limit exceeded for {client_ip}: "
                f"{len(request_times)}/{self.max_requests}"
            )
            return False

        request_times.append(now)
        return True

    def _cleanup_old_entries(self, now: float):
        """Remove IPs with no recent requests"""
        cutoff = now - self.window_seconds
        to_remove = []

        for ip, times in self._requests.items():
            times[:] = [t for t in times if t > cutoff]
            if not times:
                to_remove.append(ip)

        for ip in to_remove:
            del self._requests[ip]

        self._last_cleanup = now


class IPWhitelist:
    """
    IP whitelist with file-based persistence

    Reads file on EVERY is_allowed() check - instant updates without restart!

    File format (whitelist.txt):
        # Comments
        192.168.1.100
        127.0.0.1
    """

    def __init__(
            self,
            allowed_ips: list[str] = None,
            logger: Optional[logging.Logger] = None,
            whitelist_file: Optional[str] = None
    ):
        """
        Initialize IP whitelist

        Args:
            allowed_ips: Initial IPs (optional if using file)
            logger: Logger instance
            whitelist_file: Path to file (reads on every check!)
        """
        self.whitelist_file = whitelist_file
        self.logger = logger or logging.getLogger(__name__)
        self.allowed_ips = set(allowed_ips) if allowed_ips else None

        if whitelist_file:
            self._load_from_file()
            self.logger.info(f"IP Whitelist: File mode ({whitelist_file})")
        elif self.allowed_ips:
            self.logger.info(f"IP Whitelist: {len(self.allowed_ips)} IPs")
        else:
            self.logger.info("IP Whitelist: All allowed")

    def is_allowed(self, client_ip: str) -> bool:
        """
        Check if IP is allowed

        READS FILE ON EVERY CALL for instant updates!
        """
        # Reload from file on every check
        if self.whitelist_file:
            self._load_from_file()

        # No whitelist = allow all
        if self.allowed_ips is None:
            return True

        allowed = client_ip in self.allowed_ips

        if not allowed:
            self.logger.warning(f"IP blocked: {client_ip}")

        return allowed

    def _load_from_file(self):
        """Load whitelist from file"""
        try:
            with open(self.whitelist_file, 'r') as f:
                ips = []
                for line in f:
                    line = line.strip()
                    if line and not line.startswith('#'):
                        ips.append(line)

            self.allowed_ips = set(ips) if ips else None

        except FileNotFoundError:
            self.allowed_ips = None

        except Exception as e:
            self.logger.error(f"Error reading whitelist: {e}")

    def _save_to_file(self):
        """Save whitelist to file"""
        if not self.whitelist_file:
            return

        try:
            os.makedirs(os.path.dirname(self.whitelist_file) or '.', exist_ok=True)

            with open(self.whitelist_file, 'w') as f:
                f.write("# IP Whitelist\n")
                f.write(f"# Updated: {datetime.now().isoformat()}\n\n")

                if self.allowed_ips:
                    for ip in sorted(self.allowed_ips):
                        f.write(f"{ip}\n")

            self.logger.info(f"Whitelist saved ({len(self.allowed_ips) if self.allowed_ips else 0} IPs)")

        except Exception as e:
            self.logger.error(f"Error saving whitelist: {e}")

    def add(self, ip: str):
        """Add IP and save to file"""
        if self.allowed_ips is None:
            self.allowed_ips = set()

        self.allowed_ips.add(ip)
        self.logger.info(f"Added IP: {ip}")

        if self.whitelist_file:
            self._save_to_file()

    def remove(self, ip: str):
        """Remove IP and save to file"""
        if self.allowed_ips and ip in self.allowed_ips:
            self.allowed_ips.remove(ip)
            self.logger.info(f"Removed IP: {ip}")

            if self.whitelist_file:
                self._save_to_file()

    def get_all_ips(self) -> Optional[list[str]]:
        """Get all allowed IPs"""
        if self.whitelist_file:
            self._load_from_file()

        return sorted(self.allowed_ips) if self.allowed_ips else None
