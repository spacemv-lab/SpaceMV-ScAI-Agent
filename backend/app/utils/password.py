"""
密码加密和验证工具

参考 account_backend 的密码加密逻辑
"""
import base64
import binascii
import hashlib
import logging
import re

logger = logging.getLogger(__name__)


password_pattern = r"^(?=.*[a-zA-Z])(?=.*\d).{8,}$"


def valid_password(password: str) -> str:
    """
    验证密码格式
    
    Args:
        password: 密码字符串
    
    Returns:
        如果密码有效，返回密码本身
    
    Raises:
        ValueError: 如果密码不符合要求
    """
    pattern = password_pattern
    if re.match(pattern, password) is not None:
        return password
    
    raise ValueError("密码必须包含字母和数字，且长度至少为8位")


def hash_password(password_str: str, salt_byte: bytes) -> bytes:
    """
    使用 PBKDF2-HMAC-SHA256 加密密码
    
    Args:
        password_str: 明文密码
        salt_byte: 盐值（字节）
    
    Returns:
        加密后的密码（字节）
    """
    dk = hashlib.pbkdf2_hmac("sha256", password_str.encode("utf-8"), salt_byte, 10000)
    return binascii.hexlify(dk)


def compare_password(password_str: str, password_hashed_base64: str, salt_base64: str) -> bool:
    """
    比较密码是否正确
    
    Args:
        password_str: 明文密码
        password_hashed_base64: 数据库中存储的加密密码（Base64 编码）
        salt_base64: 数据库中存储的盐值（Base64 编码）
    
    Returns:
        密码是否正确
    """
    try:
        computed_hash = hash_password(password_str, base64.b64decode(salt_base64))
        stored_hash = base64.b64decode(password_hashed_base64)
        return computed_hash == stored_hash
    except Exception as e:
        logger.exception("Compare password failed")
        return False
