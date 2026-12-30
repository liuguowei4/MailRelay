"""Runtime settings. Only the entrypoint reads .env or process variables."""
import os
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
VERSION = "1.4.0"


def _number(name: str, default: int, maximum: int) -> int:
    value = int(os.getenv(name, str(default)))
    if not 1 <= value <= maximum:
        raise ValueError(f"{name} 应为 1 到 {maximum} 之间的整数")
    return value


def _flag(name: str, default: bool) -> bool:
    value = os.getenv(name, str(default)).lower().strip()
    if value not in ("true", "false", "1", "0"):
        raise ValueError(f"{name} 应为 true 或 false")
    return value in ("true", "1")


@dataclass(frozen=True)
class Settings:
    data_dir: Path = ROOT / "data"
    host: str = "127.0.0.1"
    port: int = 8080
    master_key: str = field(default="", repr=False)
    admin_token: str = field(default="", repr=False)
    dry_run: bool = True
    desktop: bool = False
    poll_interval: int = 30
    timeout: int = 15
    cooldown_hours: int = 24
    per_minute: int = 5
    per_hour: int = 50
    batch_size: int = 30
    scan_workers: int = 3
    max_bytes: int = 20 * 1024**2
    whitelist: tuple[str, ...] = ()
    timezone: ZoneInfo = field(default_factory=lambda: ZoneInfo("Asia/Shanghai"))

    @classmethod
    def load(cls) -> "Settings":
        load_dotenv(ROOT / ".env", interpolate=False)
        return cls(
            data_dir=Path(os.getenv("DATA_DIR", str(cls.data_dir))).resolve(),
            host=os.getenv("HOST", cls.host),
            port=_number("PORT", cls.port, 65535),
            master_key=os.getenv("MASTER_KEY", "").strip(),
            admin_token=os.getenv("ADMIN_TOKEN", "").strip(),
            dry_run=_flag("DRY_RUN", cls.dry_run),
            poll_interval=_number("POLL_INTERVAL", cls.poll_interval, 86400),
            timeout=_number("MAIL_TIMEOUT", cls.timeout, 300),
            cooldown_hours=_number("COOLDOWN_HOURS", cls.cooldown_hours, 8760),
            per_minute=_number("MAX_PER_MINUTE", cls.per_minute, 10000),
            per_hour=_number("MAX_PER_HOUR", cls.per_hour, 100000),
            batch_size=_number("BATCH_SIZE", cls.batch_size, 500),
            scan_workers=_number("SCAN_WORKERS", cls.scan_workers, 8),
            max_bytes=_number("MAX_MESSAGE_MB", 20, 100) * 1024**2,
            whitelist=tuple(x.strip().lower() for x in os.getenv("SENDER_WHITELIST", "").split(",") if x.strip()),
            timezone=ZoneInfo(os.getenv("TIMEZONE", "Asia/Shanghai")),
        )
