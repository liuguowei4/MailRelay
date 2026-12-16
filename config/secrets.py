import logging
import os

from cryptography.fernet import Fernet, InvalidToken

from config import Settings


class Vault:
    def __init__(self, settings: Settings, has_accounts: bool):
        path = settings.data_dir / "master.key"
        if settings.master_key:
            key = settings.master_key.encode("ascii")
        elif path.exists():
            key = path.read_bytes().strip()
        elif has_accounts:
            raise RuntimeError("已有邮箱配置，密钥缺失。请恢复 master.key 或设置原 MASTER_KEY。")
        else:
            key = Fernet.generate_key()
            with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
                f.write(key)
            logging.warning("已生成本地密钥 %s，请妥善保管并单独备份。", path)
        self._cipher = Fernet(key)

    def encrypt(self, password: str) -> str:
        return self._cipher.encrypt(password.encode()).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._cipher.decrypt(ciphertext).decode()
        except InvalidToken:
            raise RuntimeError("无法解密邮箱凭据，请检查 MASTER_KEY 或恢复原密钥。") from None
