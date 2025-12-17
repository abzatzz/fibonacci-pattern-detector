"""
Fiba Tracker - REST API Service

FastAPI-based REST API for system control and monitoring.
Provides endpoints for ticker management, health checks, and statistics.
"""

import logging
from typing import Optional, List
from fastapi import FastAPI, HTTPException
from utils.rate_limiter import RateLimiter, IPWhitelist
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import uvicorn

from models.enums import Direction


# =============================================================================
# REQUEST/RESPONSE MODELS
# =============================================================================

class ResetFibaRequest(BaseModel):
    """Request model for fiba reset"""
    symbol: str
    direction: str  # "LONG" or "SHORT"


class ErrorResponse(BaseModel):
    """Standard error response"""
    error: str
    details: Optional[str] = None


class SuccessResponse(BaseModel):
    """Standard success response"""
    success: bool
    message: str


# =============================================================================
# REST API SERVICE
# =============================================================================

class RestAPIService:
    """
    REST API service for Fiba Tracker

    Endpoints:
    - GET  /health              - System health status
    - GET  /tickers             - List all running tickers
    - GET  /tickers/{symbol}    - Get specific ticker state
    - POST /tickers/{symbol}/reset  - Reset fiba for ticker
    - GET  /statistics          - System statistics
    - GET  /version             - API version info

    Usage:
        api_service = RestAPIService(
            ticker_manager=ticker_manager,
            health_checker=health_checker,
            logger=logger,
            host="0.0.0.0",
            port=8000
        )

        await api_service.start()
        # ... server running ...
        await api_service.stop()
    """

    def __init__(
            self,
            ticker_manager,  # TickerManager
            health_checker,  # HealthChecker
            logger: logging.Logger,
            host: str = "0.0.0.0",
            port: int = 8000,
            api_prefix: str = "/api",
            cors_origins: List[str] = None,
            rate_limiting_enabled: bool = True,
            max_requests_per_minute: int = 200,
            whitelist_file: Optional[str] = None,
            admin_api_key: Optional[str] = None
    ):
        """
        Initialize REST API service

        Args:
            ticker_manager: Ticker manager instance
            health_checker: Health checker instance
            logger: Logger instance
            host: API server host
            port: API server port
            api_prefix: API route prefix
            cors_origins: List of allowed CORS origins (default: ["*"])
        """
        self.ticker_manager = ticker_manager
        self.health_checker = health_checker
        self.logger = logger
        self.host = host
        self.port = port
        self.api_prefix = api_prefix
        self.cors_origins = cors_origins or ["*"]

        # Create FastAPI app
        self.app = FastAPI(
            title="Fiba Tracker API",
            description="REST API for Fiba Tracker cryptocurrency monitoring system",
            version="1.0.0"
        )

        # Add CORS middleware
        self.app.add_middleware(
            CORSMiddleware,
            allow_origins=self.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"]
        )

        # Rate limiting setup
        self.rate_limiting_enabled = rate_limiting_enabled
        self.admin_api_key = admin_api_key
        self.broadcast_manager = None  # Will be set by Application

        if rate_limiting_enabled:
            self.rate_limiter = RateLimiter(
                max_requests=max_requests_per_minute,
                window_seconds=60,
                logger=logger
            )
            self.ip_whitelist = IPWhitelist(
                whitelist_file=whitelist_file,
                logger=logger
            )
            logger.info("✓ Rate limiting enabled for REST API")
        else:
            self.rate_limiter = None
            self.ip_whitelist = None
            logger.info("⚠ Rate limiting DISABLED for REST API")

        # Add rate limiting middleware
        @self.app.middleware("http")
        async def rate_limit_middleware(request, call_next):
            """Rate limiting middleware"""
            from fastapi import Request

            # Skip rate limiting for admin endpoints (protected by API key)
            if request.url.path.startswith(f"{self.api_prefix}/admin"):
                return await call_next(request)

            if self.rate_limiting_enabled:
                client_ip = request.client.host

                # Check IP whitelist
                if self.ip_whitelist and not self.ip_whitelist.is_allowed(client_ip):
                    self.logger.warning(f"Blocked request from {client_ip} (not in whitelist)")
                    return JSONResponse(
                        status_code=403,
                        content={"error": "IP not allowed"}
                    )

                # Check rate limit
                if self.rate_limiter and not self.rate_limiter.is_allowed(client_ip):
                    self.logger.warning(f"Rate limit exceeded for {client_ip}")
                    return JSONResponse(
                        status_code=429,
                        content={"error": "Rate limit exceeded"}
                    )

            response = await call_next(request)
            return response

        # Setup routes
        self._setup_routes()

        # Server state
        self.server = None
        self.running = False

        self.logger.info(
            f"RestAPIService initialized (http://{host}:{port}{api_prefix})"
        )

    # =========================================================================
    # LIFECYCLE
    # =========================================================================

    async def start(self):
        """
        Start REST API server

        Runs uvicorn server in background.
        """
        if self.running:
            self.logger.warning("REST API already running")
            return

        self.logger.info(f"Starting REST API on {self.host}:{self.port}")

        # Configure uvicorn
        config = uvicorn.Config(
            self.app,
            host=self.host,
            port=self.port,
            log_level="info",
            access_log=False  # Use our logger instead
        )

        self.server = uvicorn.Server(config)
        self.running = True

        # Run in background
        import asyncio
        asyncio.create_task(self.server.serve())

        self.logger.info(
            f"REST API started on http://{self.host}:{self.port}{self.api_prefix}"
        )

    async def stop(self):
        """
        Stop REST API server
        """
        if not self.running:
            return

        self.logger.info("Stopping REST API...")

        self.running = False

        if self.server:
            self.server.should_exit = True

        self.logger.info("REST API stopped")

    # =========================================================================
    # ROUTE SETUP
    # =========================================================================

    def _setup_routes(self):
        """
        Setup FastAPI routes
        """
        prefix = self.api_prefix

        # Health endpoint
        @self.app.get(f"{prefix}/health")
        async def get_health():
            """Get system health status"""
            try:
                health = await self.health_checker.get_health()
                return JSONResponse(content=health)
            except Exception as e:
                self.logger.error(f"Health check failed: {e}", exc_info=True)
                raise HTTPException(status_code=500, detail=str(e))

        # List all tickers
        @self.app.get(f"{prefix}/tickers")
        async def list_tickers():
            """Get list of all running tickers"""
            try:
                symbols = self.ticker_manager.get_running_tickers()
                return JSONResponse(content={
                    'count': len(symbols),
                    'symbols': symbols
                })
            except Exception as e:
                self.logger.error(f"Failed to list tickers: {e}", exc_info=True)
                raise HTTPException(status_code=500, detail=str(e))

        # Get specific ticker state
        @self.app.get(f"{prefix}/tickers/{{symbol}}")
        async def get_ticker(symbol: str):
            """Get state for specific ticker"""
            try:
                state = self.ticker_manager.get_ticker_state(symbol)

                if not state:
                    raise HTTPException(
                        status_code=404,
                        detail=f"Ticker {symbol} not found"
                    )

                # Serialize TickerDynamic to dict
                return JSONResponse(content=state.to_dict())

            except HTTPException:
                raise
            except Exception as e:
                self.logger.error(
                    f"Failed to get ticker {symbol}: {e}",
                    exc_info=True
                )
                raise HTTPException(status_code=500, detail=str(e))

        # Reset fiba
        @self.app.post(f"{prefix}/tickers/{{symbol}}/reset")
        async def reset_fiba(symbol: str, request: ResetFibaRequest):
            """Reset fiba for ticker"""
            try:
                # Validate direction
                if request.direction not in ["LONG", "SHORT"]:
                    raise HTTPException(
                        status_code=400,
                        detail="Direction must be 'LONG' or 'SHORT'"
                    )

                direction = Direction[request.direction]

                # Reset fiba
                await self.ticker_manager.reset_fiba(symbol, direction)

                return JSONResponse(content={
                    'success': True,
                    'message': f"Reset {direction.value} fiba for {symbol}"
                })

            except ValueError as e:
                raise HTTPException(status_code=404, detail=str(e))

            except HTTPException:
                raise

            except Exception as e:
                self.logger.error(
                    f"Failed to reset fiba for {symbol}: {e}",
                    exc_info=True
                )
                raise HTTPException(status_code=500, detail=str(e))

        # Get statistics
        @self.app.get(f"{prefix}/statistics")
        async def get_statistics():
            """Get system statistics"""
            try:
                health = await self.health_checker.get_health()

                return JSONResponse(content={
                    'uptime_seconds': health['uptime_seconds'],
                    'tickers': health['tickers'],
                    'database': health['database'],
                    'websocket': health['websocket'],
                    'system': health['system']
                })

            except Exception as e:
                self.logger.error(
                    f"Failed to get statistics: {e}",
                    exc_info=True
                )
                raise HTTPException(status_code=500, detail=str(e))

        # Version info
        @self.app.get(f"{prefix}/version")
        async def get_version():
            """Get API version info"""
            return JSONResponse(content={
                'api_version': '1.0.0',
                'service': 'Fiba Tracker',
                'status': 'running' if self.running else 'stopped'
            })

        # Root endpoint
        @self.app.get("/")
        async def root():
            """Root endpoint"""
            return JSONResponse(content={
                'service': 'Fiba Tracker API',
                'version': '1.0.0',
                'endpoints': {
                    'health': f'{prefix}/health',
                    'tickers': f'{prefix}/tickers',
                    'statistics': f'{prefix}/statistics',
                    'docs': '/docs'
                }
            })

        # Admin: Add IP to whitelist
        @self.app.post(f"{prefix}/admin/whitelist/add")
        async def add_to_whitelist(ip: str, admin_key: str):
            """Add IP to whitelist (requires admin key)"""
            if not self.admin_api_key or admin_key != self.admin_api_key:
                raise HTTPException(status_code=403, detail="Invalid admin key")

            if not self.ip_whitelist:
                raise HTTPException(status_code=400, detail="Whitelist not enabled")

            self.ip_whitelist.add(ip)

            # Also add to BroadcastManager whitelist
            if self.broadcast_manager and self.broadcast_manager.ip_whitelist:
                self.broadcast_manager.ip_whitelist.add(ip)

            self.logger.info(f"Admin: Added {ip} to whitelist")

            return JSONResponse(content={
                "success": True,
                "message": f"Added {ip} to whitelist",
                "ip": ip
            })

        # Admin: Remove IP from whitelist
        @self.app.post(f"{prefix}/admin/whitelist/remove")
        async def remove_from_whitelist(ip: str, admin_key: str):
            """Remove IP from whitelist (requires admin key)"""

            if not self.admin_api_key or admin_key != self.admin_api_key:
                raise HTTPException(status_code=403, detail="Invalid admin key")

            if not self.ip_whitelist:
                raise HTTPException(status_code=400, detail="Whitelist not enabled")

            self.ip_whitelist.remove(ip)

            # Also remove from BroadcastManager
            if self.broadcast_manager and self.broadcast_manager.ip_whitelist:
                self.broadcast_manager.ip_whitelist.remove(ip)

            self.logger.info(f"Admin: Removed {ip} from whitelist")

            return JSONResponse(content={
                "success": True,
                "message": f"Removed {ip} from whitelist",
                "ip": ip
            })

        # Admin: Get whitelist
        @self.app.get(f"{prefix}/admin/whitelist")
        async def get_whitelist(admin_key: str):
            """Get current whitelist (requires admin key)"""

            if not self.admin_api_key or admin_key != self.admin_api_key:
                raise HTTPException(status_code=403, detail="Invalid admin key")

            if not self.ip_whitelist:
                return JSONResponse(content={
                    "whitelist_enabled": False,
                    "allowed_ips": "all"
                })

            ips = self.ip_whitelist.get_all_ips()

            return JSONResponse(content={
                "whitelist_enabled": True,
                "allowed_ips": ips if ips else [],
                "count": len(ips) if ips else 0
            })

    def __repr__(self) -> str:
        """String representation for debugging"""
        status = "running" if self.running else "stopped"
        return f"RestAPIService({status}, http://{self.host}:{self.port})"
