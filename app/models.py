from __future__ import annotations
from dataclasses import dataclass, field

ORDER_STATUSES: tuple[str, ...] = (
    "new",
    "assembling",
    "shipped",
    "completed",
    "cancelled",
)

STATUS_TITLES: dict[str, str] = {
    "new": "Новый",
    "assembling": "Собирается",
    "shipped": "В доставке",
    "completed": "Завершён",
    "cancelled": "Отменён",
}

PRODUCT_SORTS: dict[str, str] = {
    "name_asc": "По названию (А–Я)",
    "name_desc": "По названию (Я–А)",
    "price_asc": "Сначала дешевле",
    "price_desc": "Сначала дороже",
    "stock_asc": "По остатку",
}

ORDER_SORTS: dict[str, str] = {
    "new": "Сначала новые",
    "old": "Сначала старые",
    "total_desc": "По сумме (убыв.)",
    "total_asc": "По сумме (возр.)",
}


@dataclass
class User:
    """Покупатель или администратор магазина."""
    id: int
    full_name: str
    email: str
    phone: str
    role: str
    avatar_path: str
    created_at: str

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    @classmethod
    def from_row(cls, row: dict) -> "User":
        return cls(
            id=int(row["id"]),
            full_name=row["full_name"],
            email=row["email"],
            phone=row["phone"],
            role=row["role"],
            avatar_path=row["avatar_path"],
            created_at=row["created_at"],
        )


@dataclass
class Category:
    """Категория каталога."""
    id: int
    name: str


@dataclass
class Product:
    """Товар интернет-магазина."""
    id: int
    category_id: int
    category_name: str
    name: str
    description: str
    price: float
    stock: int
    image_path: str
    is_active: bool


@dataclass
class CartItem:
    """Позиция корзины."""
    id: int
    product_id: int
    product_name: str
    unit_price: float
    quantity: int
    stock: int
    image_path: str
    is_active: bool

    @property
    def line_total(self) -> float:
        return round(self.unit_price * self.quantity, 2)


@dataclass
class OrderItem:
    """Сохранённая позиция заказа."""
    id: int
    product_id: int
    product_name: str
    unit_price: float
    quantity: int
    line_total: float


@dataclass
class Order:
    """Заказ покупателя."""
    id: int
    user_id: int
    customer_name: str
    status: str
    delivery_address: str
    comment: str
    subtotal: float
    discount: float
    delivery_cost: float
    total: float
    created_at: str
    items: list[OrderItem] = field(default_factory=list)

    @property
    def status_title(self) -> str:
        return STATUS_TITLES.get(self.status, self.status)


@dataclass
class CostBreakdown:
    """Результат расчёта стоимости."""
    subtotal: float
    discount: float
    delivery: float
    total: float

    @property
    def discount_percent(self) -> int:
        if self.subtotal <= 0 or self.discount <= 0:
            return 0
        return int(round(self.discount / self.subtotal * 100))