import re


def validate_email(email: str) -> str:
    email = email.strip().lower()
    if not re.match(r"^[^@]+@[^@]+\.[^@]+$", email):
        raise ValueError("Некорректный email")
    return email


def validate_password(password: str) -> str:
    if len(password) < 6:
        raise ValueError("Пароль должен быть не короче 6 символов")
    return password


def normalize_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", phone)
    if len(digits) == 11 and digits.startswith("8"):
        digits = "7" + digits[1:]
    if len(digits) != 11 or not digits.startswith("7"):
        raise ValueError("Некорректный телефон")
    return f"+{digits}"


def validate_person_name(name: str) -> str:
    name = name.strip()
    if len(name) < 2:
        raise ValueError("Имя слишком короткое")
    return name


def validate_search(search: str) -> str:
    return search.strip()


def validate_short_name(name: str, field: str, min_len: int, max_len: int) -> str:
    name = name.strip()
    if len(name) < min_len:
        raise ValueError(f"{field} слишком короткое")
    if len(name) > max_len:
        raise ValueError(f"{field} слишком длинное")
    return name


def validate_description(description: str) -> str:
    return description.strip()


def validate_price(price: float) -> float:
    if price < 0:
        raise ValueError("Цена не может быть отрицательной")
    return round(price, 2)


def validate_stock(stock: int) -> int:
    if stock < 0:
        raise ValueError("Остаток не может быть отрицательным")
    return stock


def validate_image_path(path: str) -> str:
    return path.strip()


def validate_quantity(quantity: int) -> int:
    if quantity <= 0:
        raise ValueError("Количество должно быть больше 0")
    return quantity


def validate_address(address: str) -> str:
    address = address.strip()
    if len(address) < 5:
        raise ValueError("Адрес слишком короткий")
    return address


def validate_comment(comment: str) -> str:
    return comment.strip()