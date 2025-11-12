"""
Fiba Tracker - Health Checker

Monitors system health and provides metrics.
Tracks tickers, database, WebSocket, and resource usage.
"""

import asyncio
import logging
import time
import psutil
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from sqlalchemy import text


class HealthChecker:
    """
    Monitors system health and provides metrics

    Tracks:
    - Ticker health (running, failed, reconnecting)
    - Database connection pool status
    - WebSocket clients count
    - Memory and CPU usage
    - Recent errors count
    - System uptime

    Usage:
        health_checker = HealthChecker(
            ticker_manager=ticker_manager,
            db_manager=db_manager,
            broadcast_manager=broadcast_manager,
            logger=logger
        )

        # Get health status
        health = await health_checker.get_health()

        # Check if healthy
        is_healthy = await health_checker.is_healthy()
    """

    def __init__(
        self,
        ticker_manager,  # TickerManager
        db_manager,  # DBManager
        broadcast_manager,  # BroadcastManager
        logger: logging.Logger,
        check_interval: int = 30,
        error_threshold: int = 10
    ):
        """
        Initialize health checker

        Args:
            ticker_manager: Ticker manager instance
            db_manager: Database manager instance
            broadcast_manager: Broadcast manager instance
            logger: Logger instance
            check_interval: Seconds between health checks
            error_threshold: Maximum errors before unhealthy status
        """
        self.ticker_manager = ticker_manager
        self.db_manager = db_manager
        self.broadcast_manager = broadcast_manager
        self.logger = logger
        self.check_interval = check_interval
        self.error_threshold = error_threshold

        # State
        self.running = False
        self.check_task = None
        self.start_time = time.time()

        # Error tracking
        self.recent_errors: List[Dict[str, Any]] = []
        self.max_errors_stored = 100

        self.logger.info("HealthChecker initialized")

    # =========================================================================
    # LIFECYCLE
    # =========================================================================

    async def start(self):
        """
        Start periodic health checks

        Creates background task that runs every check_interval seconds.
        """
        if self.running:
            self.logger.warning("HealthChecker already running")
            return

        self.running = True
        self.start_time = time.time()
        self.check_task = asyncio.create_task(self._check_loop())

        self.logger.info(
            f"HealthChecker started (check every {self.check_interval}s)"
        )

    async def stop(self):
        """
        Stop periodic health checks
        """
        if not self.running:
            return

        self.logger.info("Stopping HealthChecker...")

        self.running = False

        if self.check_task:
            self.check_task.cancel()
            try:
                await self.check_task
            except asyncio.CancelledError:
                pass

        self.logger.info("HealthChecker stopped")

    # =========================================================================
    # HEALTH STATUS
    # =========================================================================

    async def get_health(self) -> Dict[str, Any]:
        """
        Get comprehensive health status

        Returns:
            Dictionary with health metrics:
            {
                'healthy': bool,
                'timestamp': int,
                'uptime_seconds': float,
                'tickers': {...},
                'database': {...},
                'websocket': {...},
                'system': {...},
                'errors': {...}
            }
        """
        # Ticker metrics
        ticker_metrics = self._get_ticker_metrics()

        # Database metrics
        db_metrics = await self._get_database_metrics()

        # WebSocket metrics
        ws_metrics = self._get_websocket_metrics()

        # System metrics
        system_metrics = self._get_system_metrics()

        # Error metrics
        error_metrics = self._get_error_metrics()

        # Calculate overall health
        healthy = self._calculate_health(
            ticker_metrics,
            db_metrics,
            error_metrics
        )

        return {
            'healthy': healthy,
            'timestamp': int(time.time() * 1000),
            'uptime_seconds': time.time() - self.start_time,
            'tickers': ticker_metrics,
            'database': db_metrics,
            'websocket': ws_metrics,
            'system': system_metrics,
            'errors': error_metrics
        }

    async def is_healthy(self) -> bool:
        """
        Quick health check

        Returns:
            True if system is healthy
        """
        health = await self.get_health()
        return health['healthy']

    # =========================================================================
    # ERROR TRACKING
    # =========================================================================

    def record_error(
        self,
        error_type: str,
        message: str,
        details: Optional[Dict[str, Any]] = None
    ):
        """
        Record error for health tracking

        Args:
            error_type: Error type (ticker_failure, db_error, etc.)
            message: Error message
            details: Additional error details
        """
        error_record = {
            'timestamp': int(time.time() * 1000),
            'type': error_type,
            'message': message,
            'details': details or {}
        }

        self.recent_errors.append(error_record)

        # Keep only recent errors
        if len(self.recent_errors) > self.max_errors_stored:
            self.recent_errors = self.recent_errors[-self.max_errors_stored:]

        self.logger.debug(f"Error recorded: {error_type} - {message}")

    def clear_errors(self):
        """
        Clear error history
        """
        self.recent_errors.clear()
        self.logger.info("Error history cleared")

    # =========================================================================
    # PRIVATE METRICS COLLECTION
    # =========================================================================

    def _get_ticker_metrics(self) -> Dict[str, Any]:
        """
        Get ticker health metrics

        Returns:
            Dictionary with ticker metrics
        """
        try:
            total = self.ticker_manager.get_ticker_count()
            states = self.ticker_manager.get_all_states()

            # Count by status
            status_counts = {
                'streaming': 0,
                'recovering': 0,
                'error': 0
            }

            for state in states.values():
                status = state.status.value.lower()
                if status in status_counts:
                    status_counts[status] += 1

            return {
                'total': total,
                'streaming': status_counts['streaming'],
                'recovering': status_counts['recovering'],
                'error': status_counts['error'],
                'healthy': status_counts['error'] == 0
            }

        except Exception as e:
            self.logger.error(f"Error getting ticker metrics: {e}")
            return {
                'total': 0,
                'streaming': 0,
                'recovering': 0,
                'error': 0,
                'healthy': False
            }

    async def _get_database_metrics(self) -> Dict[str, Any]:
        """
        Get database health metrics

        Returns:
            Dictionary with database metrics
        """
        try:
            # Check if database is accessible
            async with self.db_manager.session_maker() as session:
                # Simple query to test connection
                await session.execute(text("SELECT 1"))

            # Get pool statistics (if available)
            pool_size = getattr(self.db_manager.engine.pool, 'size', lambda: 0)()
            pool_checkedin = getattr(
                self.db_manager.engine.pool,
                'checkedin',
                lambda: 0
            )()

            return {
                'connected': True,
                'pool_size': pool_size,
                'pool_available': pool_checkedin,
                'healthy': True
            }

        except Exception as e:
            self.logger.error(f"Error getting database metrics: {e}")
            return {
                'connected': False,
                'error': str(e),
                'healthy': False
            }

    def _get_websocket_metrics(self) -> Dict[str, Any]:
        """
        Get WebSocket health metrics

        Returns:
            Dictionary with WebSocket metrics
        """
        try:
            stats = self.broadcast_manager.get_statistics()

            return {
                'running': stats['running'],
                'active_clients': stats['active_connections'],
                'total_connections': stats['total_connections'],
                'messages_sent': stats['total_messages_sent'],
                'healthy': stats['running']
            }

        except Exception as e:
            self.logger.error(f"Error getting WebSocket metrics: {e}")
            return {
                'running': False,
                'error': str(e),
                'healthy': False
            }

    def _get_system_metrics(self) -> Dict[str, Any]:
        """
        Get system resource metrics

        Returns:
            Dictionary with system metrics
        """
        try:
            # Memory usage
            memory = psutil.virtual_memory()

            # CPU usage
            cpu_percent = psutil.cpu_percent(interval=0.1)

            # Disk usage
            disk = psutil.disk_usage('/')

            return {
                'memory_percent': memory.percent,
                'memory_available_mb': memory.available / (1024 * 1024),
                'cpu_percent': cpu_percent,
                'disk_percent': disk.percent,
                'disk_available_gb': disk.free / (1024 * 1024 * 1024)
            }

        except Exception as e:
            self.logger.error(f"Error getting system metrics: {e}")
            return {
                'error': str(e)
            }

    def _get_error_metrics(self) -> Dict[str, Any]:
        """
        Get error metrics

        Returns:
            Dictionary with error metrics
        """
        # Count errors in last hour
        one_hour_ago = (time.time() - 3600) * 1000

        recent_count = sum(
            1 for error in self.recent_errors
            if error['timestamp'] > one_hour_ago
        )

        return {
            'total_errors': len(self.recent_errors),
            'errors_last_hour': recent_count,
            'recent_errors': self.recent_errors[-10:],  # Last 10 errors
            'healthy': recent_count < self.error_threshold
        }

    def _calculate_health(
        self,
        ticker_metrics: Dict[str, Any],
        db_metrics: Dict[str, Any],
        error_metrics: Dict[str, Any]
    ) -> bool:
        """
        Calculate overall health status

        Args:
            ticker_metrics: Ticker metrics
            db_metrics: Database metrics
            error_metrics: Error metrics

        Returns:
            True if system is healthy
        """
        return (
            ticker_metrics.get('healthy', False) and
            db_metrics.get('healthy', False) and
            error_metrics.get('healthy', False)
        )

    # =========================================================================
    # BACKGROUND CHECK LOOP
    # =========================================================================

    async def _check_loop(self):
        """
        Background task that performs periodic health checks
        """
        self.logger.debug("Health check loop started")

        while self.running:
            try:
                await asyncio.sleep(self.check_interval)

                if not self.running:
                    break

                # Perform health check
                health = await self.get_health()

                # Log if unhealthy
                if not health['healthy']:
                    self.logger.warning(
                        f"System unhealthy: "
                        f"tickers={health['tickers']['healthy']}, "
                        f"db={health['database']['healthy']}, "
                        f"errors={health['errors']['errors_last_hour']}"
                    )

            except asyncio.CancelledError:
                break

            except Exception as e:
                self.logger.error(f"Error in health check loop: {e}", exc_info=True)

        self.logger.debug("Health check loop stopped")

    def __repr__(self) -> str:
        """String representation for debugging"""
        status = "running" if self.running else "stopped"
        uptime = int(time.time() - self.start_time)
        return f"HealthChecker({status}, uptime={uptime}s)"
