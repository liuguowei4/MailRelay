"""可编辑的连接建议，实际值以用户的邮箱服务商为准。"""


def _preset(name: str, domain: str) -> dict:
    return {
        "name": name, "imap_host": f"imap.{domain}", "imap_port": 993,
        "imap_security": "ssl", "smtp_host": f"smtp.{domain}",
        "smtp_port": 465, "smtp_security": "ssl",
    }


PRESETS = [
    _preset("Gmail", "gmail.com"),
    _preset("QQ 邮箱", "qq.com"),
    _preset("网易 163", "163.com"),
    _preset("腾讯企业邮", "exmail.qq.com"),
    _preset("阿里企业邮箱", "qiye.aliyun.com"),
]
