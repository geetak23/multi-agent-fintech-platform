# File: memory/redis_memory.py

import json
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional

import redis
from config.settings import settings


class RedisMemory:
    """
    Redis-based memory layer for:
    - Transaction history
    - Device activity tracking
    - Velocity checks
    - Session memory
    """

    def __init__(
        self,
        host: str = settings.redis_host,
        port: int = settings.redis_port,
        db: int = settings.redis_db,
        password: Optional[str] = settings.redis_password,
        socket_timeout: float = 0.2,
        socket_connect_timeout: float = 0.2,
    ):
        self.redis_client = redis.Redis(
            host=host,
            port=port,
            db=db,
            password=password,
            decode_responses=True,
            socket_timeout=socket_timeout,
            socket_connect_timeout=socket_connect_timeout,
        )

        # Test connection
        try:
            self.redis_client.ping()
            print("Connected to Redis successfully")
        except redis.ConnectionError as e:
            print("Redis connection failed")
            raise e

    # =========================================================
    # SAVE TRANSACTION
    # =========================================================
    def save_transaction(self, transaction_data: Dict) -> str:
        """
        Save transaction to Redis.

        Parameters:
        ----------
        transaction_data : dict
            Example:
            {
                "user_id": "U1001",
                "device_id": "D2001",
                "amount": 1500,
                "merchant": "Amazon",
                "ip_address": "192.168.1.10"
            }

        Returns:
        -------
        transaction_id : str
        """

        transaction_id = str(uuid.uuid4())

        transaction_record = {
            "transaction_id": transaction_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **transaction_data,
        }

        user_id = transaction_data.get("user_id")
        device_id = transaction_data.get("device_id")

        # -----------------------------------------------------
        # Store transaction object
        # -----------------------------------------------------
        transaction_key = f"txn:{transaction_id}"

        self.redis_client.set(
            transaction_key,
            json.dumps(transaction_record),
            ex=86400,  # 24 hours TTL
        )

        # -----------------------------------------------------
        # Add to user transaction timeline
        # -----------------------------------------------------
        if user_id:
            user_txn_key = f"user_txns:{user_id}"

            self.redis_client.lpush(
                user_txn_key,
                json.dumps(transaction_record),
            )

            # Keep only latest 100 transactions
            self.redis_client.ltrim(user_txn_key, 0, 99)

            # Expire after 7 days
            self.redis_client.expire(user_txn_key, 604800)

        # -----------------------------------------------------
        # Add to device activity timeline
        # -----------------------------------------------------
        if device_id:
            device_key = f"device_history:{device_id}"

            self.redis_client.lpush(
                device_key,
                json.dumps(transaction_record),
            )

            self.redis_client.ltrim(device_key, 0, 99)
            self.redis_client.expire(device_key, 604800)

        return transaction_id

    # =========================================================
    # GET RECENT TRANSACTIONS
    # =========================================================
    def get_recent_transactions(
        self,
        user_id: str,
        limit: int = 10,
    ) -> List[Dict]:
        """
        Retrieve recent transactions for a user.

        Parameters:
        ----------
        user_id : str
        limit : int

        Returns:
        -------
        List[Dict]
        """

        user_txn_key = f"user_txns:{user_id}"

        transactions = self.redis_client.lrange(
            user_txn_key,
            0,
            limit - 1,
        )

        return [json.loads(txn) for txn in transactions]

    # =========================================================
    # GET DEVICE HISTORY
    # =========================================================
    def get_device_history(
        self,
        device_id: str,
        limit: int = 10,
    ) -> List[Dict]:
        """
        Retrieve recent activity for a device.

        Parameters:
        ----------
        device_id : str
        limit : int

        Returns:
        -------
        List[Dict]
        """

        device_key = f"device_history:{device_id}"

        history = self.redis_client.lrange(
            device_key,
            0,
            limit - 1,
        )

        return [json.loads(item) for item in history]

    # =========================================================
    # VELOCITY CHECK
    # =========================================================
    def velocity_check(
        self,
        user_id: str,
        time_window_seconds: int = 300,
        threshold: int = 5,
    ) -> Dict:
        """
        Detect rapid transaction activity.

        Example:
        - More than 5 transactions in 5 minutes

        Returns:
        -------
        {
            "velocity_detected": True,
            "transaction_count": 7
        }
        """

        key = f"velocity:{user_id}"

        current_count = self.redis_client.incr(key)

        # Set expiry only for first transaction
        if current_count == 1:
            self.redis_client.expire(key, time_window_seconds)

        return {
            "velocity_detected": current_count > threshold,
            "transaction_count": current_count,
            "threshold": threshold,
        }

    # =========================================================
    # SESSION MEMORY
    # =========================================================
    def save_session_memory(
        self,
        session_id: str,
        data: Dict,
        ttl_seconds: int = 3600,
    ):
        """
        Store short-term session memory.

        Parameters:
        ----------
        session_id : str
        data : dict
        ttl_seconds : int
        """

        session_key = f"session:{session_id}"

        self.redis_client.set(
            session_key,
            json.dumps(data),
            ex=ttl_seconds,
        )

    def get_session_memory(self, session_id: str) -> Optional[Dict]:
        """
        Retrieve short-term session memory.
        """

        session_key = f"session:{session_id}"

        data = self.redis_client.get(session_key)

        if not data:
            return None

        return json.loads(data)

    def save_transaction_analysis(
        self,
        user_id: str,
        transaction: Dict,
        analysis: Dict,
    ) -> str:
        """
        Store the analyzed transaction and keep user/device history updated.
        """

        transaction_record = {
            **transaction,
            "analysis": analysis,
            "timestamp": transaction.get("timestamp")
            or datetime.now(timezone.utc).isoformat(),
        }

        transaction_id = transaction_record.get("transaction_id") or self.save_transaction(
            transaction_record
        )

        transaction_record["transaction_id"] = transaction_id

        transaction_key = f"txn_analysis:{transaction_id}"
        self.redis_client.set(
            transaction_key,
            json.dumps(transaction_record),
            ex=604800,
        )

        if user_id:
            user_txn_key = f"user_txns:{user_id}"
            self.redis_client.lpush(user_txn_key, json.dumps(transaction_record))
            self.redis_client.ltrim(user_txn_key, 0, 99)
            self.redis_client.expire(user_txn_key, 604800)

        device_id = transaction_record.get("device_id")
        if device_id:
            device_key = f"device_history:{device_id}"
            self.redis_client.lpush(device_key, json.dumps(transaction_record))
            self.redis_client.ltrim(device_key, 0, 99)
            self.redis_client.expire(device_key, 604800)

        return transaction_id


# =============================================================
# LOCAL TESTING
# =============================================================
if __name__ == "__main__":

    redis_memory = RedisMemory()

    # ---------------------------------------------------------
    # Sample Transaction
    # ---------------------------------------------------------
    transaction = {
        "user_id": "USER_1001",
        "device_id": "DEVICE_ABC",
        "amount": 1200,
        "merchant": "Amazon",
        "ip_address": "192.168.1.10",
    }

    txn_id = redis_memory.save_transaction(transaction)

    print(f"\n✅ Transaction Saved: {txn_id}")

    # ---------------------------------------------------------
    # Fetch recent transactions
    # ---------------------------------------------------------
    recent = redis_memory.get_recent_transactions("USER_1001")

    print("\n📌 Recent Transactions:")
    print(json.dumps(recent, indent=2))

    # ---------------------------------------------------------
    # Fetch device history
    # ---------------------------------------------------------
    device_history = redis_memory.get_device_history("DEVICE_ABC")

    print("\n📌 Device History:")
    print(json.dumps(device_history, indent=2))

    # ---------------------------------------------------------
    # Velocity Check
    # ---------------------------------------------------------
    velocity_result = redis_memory.velocity_check("USER_1001")

    print("\n📌 Velocity Check:")
    print(velocity_result)

    # ---------------------------------------------------------
    # Session Memory
    # ---------------------------------------------------------
    redis_memory.save_session_memory(
        session_id="SESSION_001",
        data={
            "last_page": "checkout",
            "risk_score": 82,
            "step": "otp_verification",
        },
    )

    session_data = redis_memory.get_session_memory("SESSION_001")

    print("\n📌 Session Memory:")
    print(session_data)
