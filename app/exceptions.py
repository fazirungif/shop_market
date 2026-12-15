class AppError(Exception):
    """Базовая ошибка приложения."""


class ValidationError(AppError):
    """Данные не прошли проверку."""


class AuthError(AppError):
    """Ошибка входа или прав доступа."""


class NotFoundError(AppError):
    """Запись не найдена."""


class StockError(AppError):
    """На складе недостаточно товара."""