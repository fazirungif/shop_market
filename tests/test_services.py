from __future__ import annotations
import pytest

from app.services import (
    OrderCalculator,
    hash_password,
    verify_password,
)
from app.validators import (
    normalize_phone,
    validate_email,
    validate_password,
    validate_price,
    validate_quantity,
    validate_stock,
)



def test_hash_password_returns_salt_and_digest():
    """Хеш имеет формат 'соль$дайджест'."""
    stored = hash_password("Secret123")
    assert "$" in stored
    salt, digest = stored.split("$", 1)
    assert len(salt) == 32   
    assert len(digest) == 64  


def test_hash_password_uses_random_salt():
    """Один и тот же пароль даёт разные хеши (соль уникальна)."""
    first = hash_password("Secret123")
    second = hash_password("Secret123")
    assert first != second


def test_verify_password_accepts_correct_password():
    stored = hash_password("Secret123")
    assert verify_password("Secret123", stored) is True


def test_verify_password_rejects_wrong_password():
    stored = hash_password("Secret123")
    assert verify_password("WrongPass", stored) is False


def test_verify_password_rejects_broken_hash():
    assert verify_password("Secret123", "not-a-valid-hash") is False



def test_calculate_empty_cart():
    calc = OrderCalculator()
    cost = calc.calculate([])
    assert cost.subtotal == 0.0
    assert cost.discount == 0.0
    assert cost.delivery == 0.0
    assert cost.total == 0.0


def test_calculate_no_discount_below_threshold():
    """Сумма меньше 8 000 ₽ — скидки нет, доставка платная."""
    calc = OrderCalculator()
    cost = calc.calculate([(2000.0, 2)])  
    assert cost.subtotal == 4000.0
    assert cost.discount == 0.0
    assert cost.delivery == 350.0
    assert cost.total == 4350.0


def test_calculate_discount_5_percent():
    """Сумма от 8 000 ₽ — скидка 5%."""
    calc = OrderCalculator()
    cost = calc.calculate([(4000.0, 2)])  
    assert cost.subtotal == 8000.0
    assert cost.discount == 400.0
    assert cost.delivery == 0.0  
    assert cost.total == 7600.0


def test_calculate_discount_10_percent():
    """Сумма от 15 000 ₽ — скидка 10%."""
    calc = OrderCalculator()
    cost = calc.calculate([(5000.0, 3)]) 
    assert cost.subtotal == 15000.0
    assert cost.discount == 1500.0
    assert cost.delivery == 0.0
    assert cost.total == 13500.0


def test_calculate_paid_delivery_below_free_threshold():
    """Сумма меньше 5 000 ₽ — доставка 350 ₽."""
    calc = OrderCalculator()
    cost = calc.calculate([(1000.0, 3)])  
    assert cost.delivery == 350.0



def test_validate_email_accepts_valid():
    assert validate_email("User@Shop.Local") == "user@shop.local"


def test_validate_email_rejects_invalid():
    with pytest.raises(ValueError):
        validate_email("not-an-email")


def test_validate_password_rejects_short():
    with pytest.raises(ValueError):
        validate_password("12345")  


def test_validate_price_rejects_negative():
    with pytest.raises(ValueError):
        validate_price(-10.0)


def test_validate_stock_rejects_negative():
    with pytest.raises(ValueError):
        validate_stock(-5)


def test_validate_quantity_rejects_zero():
    with pytest.raises(ValueError):
        validate_quantity(0)


def test_normalize_phone_converts_8_to_7():
    assert normalize_phone("8 (900) 123-45-67") == "+79001234567"


def test_normalize_phone_rejects_invalid():
    with pytest.raises(ValueError):
        normalize_phone("12345")