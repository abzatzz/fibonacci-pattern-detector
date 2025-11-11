"""
Fiba Tracker - Telegram Notifier

Sends notifications to Telegram using simple HTTP requests.
No telegram libraries - just aiohttp to Telegram Bot API.
"""

import logging
from typing import Optional
import aiohttp
import asyncio
from datetime import datetime


class TelegramNotifier:
    """
    Sends notifications to Telegram via Bot API

    Uses simple HTTP POST requests to:
    https://api.telegram.org/bot{TOKEN}/sendMessage

    No telegram libraries required - just aiohttp.

    Features:
    - Error notifications with formatting
    - Warning notifications
    - Info notifications
    - Rate limiting (prevents spam)
    - Retry logic for failed sends

    Usage:
        notifier = TelegramNotifier(
            bot_token="123456:ABC-DEF...",
            chat_id="-1001234567890",
            enabled=True,
            logger=logger
        )

        await notifier.send_error(
            message="Ticker BTCUSDT failed to start",
            error=exception
        )
    """

    def __init__(
            self,
            bot_token: str,
            chat_id: str,
            enabled: bool = True,
            logger: Optional[logging.Logger] = None,
            rate_limit_seconds: int = 60,
            max_retries: int = 3
    ):
        """
        Initialize Telegram notifier

        Args:
            bot_token: Telegram Bot API token (from @BotFather)
            chat_id: Target chat ID (user ID or group chat ID)
            enabled: Enable/disable notifications (useful for development)
            logger: Logger instance (optional)
            rate_limit_seconds: Minimum seconds between identical messages
            max_retries: Maximum retry attempts for failed sends

        Example:
            bot_token = "123456789:ABCdefGHIjklMNOpqrsTUVwxyz"
            chat_id = "-1001234567890"  # Group chat
            # or
            chat_id = "123456789"  # Private chat
        """
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.enabled = enabled
        self.logger = logger or logging.getLogger(__name__)
        self.rate_limit_seconds = rate_limit_seconds
        self.max_retries = max_retries

        # Telegram Bot API URL
        self.api_url = f"https://api.telegram.org/bot{bot_token}/sendMessage"

        # Rate limiting state
        self._last_messages = {}  # {message_hash: timestamp}

        if not enabled:
            self.logger.info("TelegramNotifier initialized (DISABLED)")
        else:
            self.logger.info(
                f"TelegramNotifier initialized "
                f"(chat_id={chat_id[:10]}..., rate_limit={rate_limit_seconds}s)"
            )

    # =========================================================================
    # PUBLIC API
    # =========================================================================

    async def send_error(
            self,
            message: str,
            error: Optional[Exception] = None,
            context: Optional[str] = None
    ):
        """
        Send error notification (🔴 emoji)

        Args:
            message: Error message
            error: Exception object (optional)
            context: Additional context (optional)

        Example:
            await notifier.send_error(
                message="Failed to start ticker BTCUSDT",
                error=exception,
                context="During application startup"
            )
        """
        text = f"🔴 *ERROR*\n\n"
        text += f"{message}\n"

        if error:
            text += f"\n*Exception*: `{type(error).__name__}`\n"
            text += f"`{str(error)}`\n"

        if context:
            text += f"\n*Context*: {context}\n"

        text += f"\n_Time_: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"

        await self._send_message(text, parse_mode="Markdown")

    async def send_warning(
            self,
            message: str,
            details: Optional[str] = None
    ):
        """
        Send warning notification (⚠️ emoji)

        Args:
            message: Warning message
            details: Additional details (optional)

        Example:
            await notifier.send_warning(
                message="High reconnect rate detected",
                details="BTCUSDT reconnected 5 times in 2 minutes"
            )
        """
        text = f"⚠️ *WARNING*\n\n"
        text += f"{message}\n"

        if details:
            text += f"\n{details}\n"

        text += f"\n_Time_: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"

        await self._send_message(text, parse_mode="Markdown")

    async def send_info(
            self,
            message: str,
            details: Optional[str] = None
    ):
        """
        Send info notification (ℹ️ emoji)

        Args:
            message: Info message
            details: Additional details (optional)

        Example:
            await notifier.send_info(
                message="System started successfully",
                details="250 tickers loaded and running"
            )
        """
        text = f"ℹ️ *INFO*\n\n"
        text += f"{message}\n"

        if details:
            text += f"\n{details}\n"

        text += f"\n_Time_: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"

        await self._send_message(text, parse_mode="Markdown")

    async def send_success(
            self,
            message: str,
            details: Optional[str] = None
    ):
        """
        Send success notification (✅ emoji)

        Args:
            message: Success message
            details: Additional details (optional)

        Example:
            await notifier.send_success(
                message="Deployment completed",
                details="All 250 tickers started successfully"
            )
        """
        text = f"✅ *SUCCESS*\n\n"
        text += f"{message}\n"

        if details:
            text += f"\n{details}\n"

        text += f"\n_Time_: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"

        await self._send_message(text, parse_mode="Markdown")

    async def send_raw(
            self,
            text: str,
            parse_mode: Optional[str] = None
    ):
        """
        Send raw message without formatting

        Args:
            text: Message text
            parse_mode: Telegram parse mode (Markdown, HTML, or None)

        Example:
            await notifier.send_raw("Custom message")
        """
        await self._send_message(text, parse_mode=parse_mode)

    # =========================================================================
    # PRIVATE IMPLEMENTATION
    # =========================================================================

    async def _send_message(
            self,
            text: str,
            parse_mode: Optional[str] = None
    ):
        """
        Send message to Telegram via Bot API

        Uses aiohttp to POST to:
        https://api.telegram.org/bot{TOKEN}/sendMessage

        Implements:
        - Rate limiting (prevents spam)
        - Retry logic (up to max_retries)
        - Error handling

        Args:
            text: Message text
            parse_mode: Telegram parse mode (Markdown, HTML, or None)
        """
        # Check if disabled
        if not self.enabled:
            self.logger.debug("TelegramNotifier disabled, skipping message")
            return

        # Rate limiting check
        if self._is_rate_limited(text):
            self.logger.debug("Message rate limited, skipping")
            return

        # Prepare payload
        payload = {
            "chat_id": self.chat_id,
            "text": text,
            "disable_web_page_preview": True
        }

        if parse_mode:
            payload["parse_mode"] = parse_mode

        # Send with retries
        for attempt in range(self.max_retries):
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.post(
                            self.api_url,
                            json=payload,
                            timeout=aiohttp.ClientTimeout(total=10)
                    ) as response:

                        # Check response
                        if response.status == 200:
                            result = await response.json()

                            if result.get("ok"):
                                self.logger.debug("Telegram message sent successfully")
                                self._update_rate_limit(text)
                                return
                            else:
                                error_msg = result.get("description", "Unknown error")
                                self.logger.error(
                                    f"Telegram API error: {error_msg}"
                                )
                        else:
                            self.logger.error(
                                f"Telegram HTTP error: {response.status}"
                            )

            except asyncio.TimeoutError:
                self.logger.warning(
                    f"Telegram send timeout (attempt {attempt + 1}/{self.max_retries})"
                )

            except aiohttp.ClientError as e:
                self.logger.warning(
                    f"Telegram send error (attempt {attempt + 1}/{self.max_retries}): {e}"
                )

            except Exception as e:
                self.logger.error(
                    f"Unexpected error sending telegram message: {e}",
                    exc_info=True
                )

            # Wait before retry (exponential backoff)
            if attempt < self.max_retries - 1:
                wait_time = 2 ** attempt  # 1s, 2s, 4s
                await asyncio.sleep(wait_time)

        # All retries failed
        self.logger.error(
            f"Failed to send telegram message after {self.max_retries} attempts"
        )

    def _is_rate_limited(self, text: str) -> bool:
        """
        Check if message is rate limited

        Prevents sending identical messages too frequently.

        Args:
            text: Message text

        Returns:
            True if rate limited, False otherwise
        """
        # Create simple hash of message (first 100 chars)
        message_hash = text[:100]

        # Check last send time
        if message_hash in self._last_messages:
            last_time = self._last_messages[message_hash]
            elapsed = datetime.now().timestamp() - last_time

            if elapsed < self.rate_limit_seconds:
                return True

        return False

    def _update_rate_limit(self, text: str):
        """
        Update rate limit timestamp for message

        Args:
            text: Message text
        """
        message_hash = text[:100]
        self._last_messages[message_hash] = datetime.now().timestamp()

        # Cleanup old entries (keep last 100)
        if len(self._last_messages) > 100:
            # Remove oldest entries
            sorted_items = sorted(
                self._last_messages.items(),
                key=lambda x: x[1]
            )
            self._last_messages = dict(sorted_items[-100:])

    def __repr__(self) -> str:
        """String representation for debugging"""
        status = "enabled" if self.enabled else "disabled"
        return f"TelegramNotifier({status}, chat_id={self.chat_id[:10]}...)"
