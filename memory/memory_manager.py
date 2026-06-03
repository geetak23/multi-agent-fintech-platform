import asyncio
import socket
from typing import Any, Dict, List, Optional

from config.settings import settings
from memory.redis_memory import RedisMemory
from utils.logger import get_logger


class MemoryManager:
    """
    Resilient memory facade over RedisMemory.
    """

    def __init__(self, redis_memory: Optional[RedisMemory] = None):
        self.redis = redis_memory
        self.logger = get_logger("memory_manager")
        self.redis_unavailable = False

    def _client(self) -> Optional[RedisMemory]:
        if self.redis:
            return self.redis
        if self.redis_unavailable:
            return None

        try:
            with socket.create_connection(
                (settings.redis_host, settings.redis_port),
                timeout=0.2,
            ):
                pass
            self.redis = RedisMemory(
                host=settings.redis_host,
                port=settings.redis_port,
                db=settings.redis_db,
                password=settings.redis_password,
            )
            return self.redis
        except Exception as exc:
            self.redis_unavailable = True
            self.logger.warning("Redis memory unavailable: %s", exc)
            return None

    async def get_recent_transactions(self, user_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        client = self._client()
        if not client or not user_id:
            return []
        return await asyncio.to_thread(client.get_recent_transactions, user_id, limit)

    async def get_device_history(self, device_id: str, limit: int = 10) -> List[Dict[str, Any]]:
        client = self._client()
        if not client or not device_id:
            return []
        return await asyncio.to_thread(client.get_device_history, device_id, limit)

    async def save_transaction_analysis(
        self,
        user_id: str,
        transaction: Dict[str, Any],
        analysis: Dict[str, Any],
    ) -> Optional[str]:
        client = self._client()
        if not client:
            return None
        return await asyncio.to_thread(client.save_transaction_analysis, user_id, transaction, analysis)
