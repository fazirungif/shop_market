from __future__ import annotations
import hashlib
import secrets
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from app.database import Database
from app.exceptions import AuthError, NotFoundError, StockError, ValidationError
from app.models import (
    ORDER_SORTS,
    ORDER_STATUSES,
    PRODUCT_SORTS,
    CartItem,
    Category,
    CostBreakdown,
    Order,
    OrderItem,
    Product,
    User,
)
from app.validators import (
    normalize_phone,
    validate_address,
    validate_comment,
    validate_description,
    validate_email,
    validate_image_path,
    validate_password,
    validate_person_name,
    validate_price,
    validate_quantity,
    validate_search,
    validate_short_name,
    validate_stock,
)


def _money(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def hash_password(password: str) -> str:
    """Хэш пароля PBKDF2-HMAC-SHA256. В базе нет открытого пароля."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        80_000,
    )
    return f"{salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, digest = stored.split("$", 1)
    except ValueError:
        return False
    check = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        80_000,
    ).hex()
    return secrets.compare_digest(check, digest)


class OrderCalculator:
    """Расчёт стоимости: скидка от суммы и стоимость доставки.
    Скидка 5% от 8 000 ₽, 10% от 15 000 ₽.
    Доставка 350 ₽, бесплатно от 5 000 ₽.
    Итог = сумма товаров − скидка + доставка.
    """
    DELIVERY_FEE = 350.0
    FREE_DELIVERY_FROM = 5000.0
    DISCOUNTS = (
        (15000.0, 0.10),
        (8000.0, 0.05),
    )

    def discount_rate(self, subtotal: float) -> float:
        for threshold, rate in self.DISCOUNTS:
            if subtotal >= threshold:
                return rate
        return 0.0

    def calculate(self, lines: list[tuple[float, int]]) -> CostBreakdown:
        subtotal = sum(
            (Decimal(str(price)) * Decimal(quantity) for price, quantity in lines),
            start=Decimal("0"),
        )
        subtotal = subtotal.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if subtotal <= 0:
            return CostBreakdown(0.0, 0.0, 0.0, 0.0)
        rate = Decimal(str(self.discount_rate(float(subtotal))))
        discount = (subtotal * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if subtotal >= Decimal(str(self.FREE_DELIVERY_FROM)):
            delivery = Decimal("0.00")
        else:
            delivery = Decimal(str(self.DELIVERY_FEE))
        total = subtotal - discount + delivery
        return CostBreakdown(
            _money(subtotal),
            _money(discount),
            _money(delivery),
            _money(total),
        )


def shop_stats(db: Database) -> dict:
    """Сводка для экрана администратора."""
    products = db.query_one(
        "SELECT COUNT(*) AS total FROM products WHERE is_active = 1"
    )
    customers = db.query_one(
        "SELECT COUNT(*) AS total FROM users WHERE role = 'customer'"
    )
    orders = db.query_one(
        "SELECT COUNT(*) AS total FROM orders WHERE status != 'cancelled'"
    )
    revenue = db.query_one(
        """
        SELECT COALESCE(SUM(total), 0) AS total
        FROM orders
        WHERE status != 'cancelled'
        """
    )
    low_stock = db.query(
        """
        SELECT name, stock
        FROM products
        WHERE is_active = 1 AND stock <= 5
        ORDER BY stock ASC, name ASC
        """
    )
    return {
        "products": int(products["total"]) if products else 0,
        "customers": int(customers["total"]) if customers else 0,
        "orders": int(orders["total"]) if orders else 0,
        "revenue": round(float(revenue["total"]), 2) if revenue else 0.0,
        "low_stock": low_stock,
    }


class AuthService:
    """Регистрация, вход и учётные записи."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def register(
        self,
        full_name: str,
        email: str,
        phone: str,
        password: str,
        role: str = "customer",
        avatar_path: str = "assets/avatars/default.png",
    ) -> User:
        if role not in ("admin", "customer"):
            raise ValidationError("Некорректная роль")
        full_name = validate_person_name(full_name)
        email = validate_email(email)
        phone = normalize_phone(phone)
        validate_password(password)
        avatar_path = validate_image_path(avatar_path)
        if self.db.query_one("SELECT id FROM users WHERE email = %s", (email,)):
            raise ValidationError("Пользователь с таким email уже зарегистрирован")
        created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        user_id = self.db.insert(
            """
            INSERT INTO users (
                full_name, email, phone, password_hash, role, avatar_path, created_at
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                full_name,
                email,
                phone,
                hash_password(password),
                role,
                avatar_path,
                created_at,
            ),
        )
        return self.get_user(user_id)

    def login(self, email: str, password: str) -> User:
        email = validate_email(email)
        row = self.db.query_one(
            """
            SELECT id, full_name, email, phone, role, avatar_path, created_at, password_hash
            FROM users
            WHERE email = %s
            """,
            (email,),
        )
        if row is None or not verify_password(password, row["password_hash"]):
            raise AuthError("Неверный email или пароль")
        return User.from_row(row)

    def get_user(self, user_id: int) -> User:
        row = self.db.query_one(
            """
            SELECT id, full_name, email, phone, role, avatar_path, created_at
            FROM users
            WHERE id = %s
            """,
            (user_id,),
        )
        if row is None:
            raise NotFoundError("Пользователь не найден")
        return User.from_row(row)

    def list_users(self, search: str = "") -> list[User]:
        search = validate_search(search)
        rows = self.db.query(
            """
            SELECT id, full_name, email, phone, role, avatar_path, created_at
            FROM users
            ORDER BY CASE role WHEN 'admin' THEN 0 ELSE 1 END, full_name
            """
        )
        users = [User.from_row(row) for row in rows]
        if not search:
            return users
        needle = search.casefold()
        return [
            user
            for user in users
            if needle in user.full_name.casefold()
            or needle in user.email.casefold()
            or needle in user.phone.casefold()
        ]

    def update_profile(self, user_id: int, full_name: str, phone: str) -> User:
        self.get_user(user_id)
        full_name = validate_person_name(full_name)
        phone = normalize_phone(phone)
        self.db.execute(
            "UPDATE users SET full_name = %s, phone = %s WHERE id = %s",
            (full_name, phone, user_id),
        )
        return self.get_user(user_id)

    def delete_user(self, user_id: int, actor_id: int) -> None:
        if user_id == actor_id:
            raise ValidationError("Нельзя удалить свою учётную запись")
        user = self.get_user(user_id)
        if user.role == "admin":
            raise ValidationError("Нельзя удалить администратора")
        orders = self.db.query_one(
            "SELECT COUNT(*) AS total FROM orders WHERE user_id = %s",
            (user_id,),
        )
        if orders and int(orders["total"]) > 0:
            raise ValidationError("У пользователя есть заказы, удаление невозможно")
        self.db.execute("DELETE FROM cart_items WHERE user_id = %s", (user_id,))
        self.db.execute("DELETE FROM users WHERE id = %s", (user_id,))


class CatalogService:
    """Каталог: категории, товары, поиск, фильтр и сортировка."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def list_categories(self) -> list[Category]:
        rows = self.db.query("SELECT id, name FROM categories ORDER BY name")
        return [Category(id=int(row["id"]), name=row["name"]) for row in rows]

    def add_category(self, name: str) -> Category:
        name = validate_short_name(name, "Категория", 2, 40)
        if self.db.query_one("SELECT id FROM categories WHERE name = %s", (name,)):
            raise ValidationError("Такая категория уже есть")
        category_id = self.db.insert(
            "INSERT INTO categories (name) VALUES (%s)",
            (name,),
        )
        return Category(id=category_id, name=name)

    def list_products(
        self,
        search: str = "",
        category_id: int | None = None,
        sort: str = "name_asc",
        include_hidden: bool = False,
        in_stock_only: bool = False,
    ) -> list[Product]:
        if sort not in PRODUCT_SORTS:
            raise ValidationError("Неизвестный способ сортировки")
        search = validate_search(search)
        clauses = ["1 = 1"]
        params: list[object] = []
        if not include_hidden:
            clauses.append("p.is_active = 1")
        if category_id is not None:
            clauses.append("p.category_id = %s")
            params.append(category_id)
        if in_stock_only:
            clauses.append("p.stock > 0")
        rows = self.db.query(
            f"""
            SELECT p.id, p.category_id, p.name, p.description, p.price, p.stock,
                   p.image_path, p.is_active, c.name AS category_name
            FROM products p
            JOIN categories c ON c.id = p.category_id
            WHERE {' AND '.join(clauses)}
            """,
            tuple(params),
        )
        products = [self._product_from_row(row) for row in rows]
        if search:
            needle = search.casefold()
            products = [
                item
                for item in products
                if needle in item.name.casefold() or needle in item.description.casefold()
            ]
        return self._sort_products(products, sort)

    def get_product(self, product_id: int) -> Product:
        row = self.db.query_one(
            """
            SELECT p.id, p.category_id, p.name, p.description, p.price, p.stock,
                   p.image_path, p.is_active, c.name AS category_name
            FROM products p
            JOIN categories c ON c.id = p.category_id
            WHERE p.id = %s
            """,
            (product_id,),
        )
        if row is None:
            raise NotFoundError("Товар не найден")
        return self._product_from_row(row)

    def add_product(
        self,
        category_id: int,
        name: str,
        description: str,
        price: float,
        stock: int,
        image_path: str,
        is_active: bool = True,
    ) -> Product:
        self._require_category(category_id)
        payload = self._clean_product(
            name, description, price, stock, image_path, is_active
        )
        product_id = self.db.insert(
            """
            INSERT INTO products (
                category_id, name, description, price, stock, image_path, is_active
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (category_id, *payload),
        )
        return self.get_product(product_id)

    def update_product(
        self,
        product_id: int,
        category_id: int,
        name: str,
        description: str,
        price: float,
        stock: int,
        image_path: str,
        is_active: bool,
    ) -> Product:
        self.get_product(product_id)
        self._require_category(category_id)
        payload = self._clean_product(
            name, description, price, stock, image_path, is_active
        )
        self.db.execute(
            """
            UPDATE products
            SET category_id = %s, name = %s, description = %s, price = %s,
                stock = %s, image_path = %s, is_active = %s
            WHERE id = %s
            """,
            (category_id, *payload, product_id),
        )
        if not is_active:
            self.db.execute(
                "DELETE FROM cart_items WHERE product_id = %s",
                (product_id,),
            )
        return self.get_product(product_id)

    def set_active(self, product_id: int, active: bool) -> Product:
        product = self.get_product(product_id)
        self.db.execute(
            "UPDATE products SET is_active = %s WHERE id = %s",
            (1 if active else 0, product_id),
        )
        if not active:
            self.db.execute(
                "DELETE FROM cart_items WHERE product_id = %s",
                (product_id,),
            )
        return self.get_product(product.id)

    def delete_product(self, product_id: int) -> str:
        """Удаляет товар или скрывает его, если он уже есть в заказах."""
        self.get_product(product_id)
        used = self.db.query_one(
            "SELECT COUNT(*) AS total FROM order_items WHERE product_id = %s",
            (product_id,),
        )
        self.db.execute("DELETE FROM cart_items WHERE product_id = %s", (product_id,))
        if used and int(used["total"]) > 0:
            self.db.execute(
                "UPDATE products SET is_active = 0 WHERE id = %s",
                (product_id,),
            )
            return "Товар скрыт из каталога, потому что он уже есть в заказах"
        self.db.execute("DELETE FROM products WHERE id = %s", (product_id,))
        return "Товар удалён"

    def _require_category(self, category_id: int) -> None:
        row = self.db.query_one(
            "SELECT id FROM categories WHERE id = %s",
            (category_id,),
        )
        if row is None:
            raise ValidationError("Выберите категорию")

    def _clean_product(
        self,
        name: str,
        description: str,
        price: float,
        stock: int,
        image_path: str,
        is_active: bool,
    ) -> tuple:
        return (
            validate_short_name(name, "Название", 2, 80),
            validate_description(description),
            validate_price(price),
            validate_stock(stock),
            validate_image_path(image_path),
            1 if is_active else 0,
        )

    def _product_from_row(self, row: dict) -> Product:
        return Product(
            id=int(row["id"]),
            category_id=int(row["category_id"]),
            category_name=row["category_name"],
            name=row["name"],
            description=row["description"],
            price=round(float(row["price"]), 2),
            stock=int(row["stock"]),
            image_path=row["image_path"],
            is_active=bool(row["is_active"]),
        )

    def _sort_products(self, products: list[Product], sort: str) -> list[Product]:
        if sort == "name_desc":
            return sorted(products, key=lambda item: item.name.casefold(), reverse=True)
        if sort == "price_asc":
            return sorted(products, key=lambda item: (item.price, item.name.casefold()))
        if sort == "price_desc":
            return sorted(products, key=lambda item: (-item.price, item.name.casefold()))
        if sort == "stock_asc":
            return sorted(products, key=lambda item: (item.stock, item.name.casefold()))
        return sorted(products, key=lambda item: item.name.casefold())


class CartService:
    """Корзина текущего пользователя."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self.catalog = CatalogService(db)
        self.calculator = OrderCalculator()

    def list_items(self, user_id: int) -> list[CartItem]:
        rows = self.db.query(
            """
            SELECT ci.id, ci.quantity, p.id AS product_id, p.name AS product_name,
                   p.price AS unit_price, p.stock, p.image_path, p.is_active
            FROM cart_items ci
            JOIN products p ON p.id = ci.product_id
            WHERE ci.user_id = %s
            ORDER BY p.name
            """,
            (user_id,),
        )
        return [
            CartItem(
                id=int(row["id"]),
                product_id=int(row["product_id"]),
                product_name=row["product_name"],
                unit_price=round(float(row["unit_price"]), 2),
                quantity=int(row["quantity"]),
                stock=int(row["stock"]),
                image_path=row["image_path"],
                is_active=bool(row["is_active"]),
            )
            for row in rows
        ]

    def calculate(self, user_id: int) -> CostBreakdown:
        items = self.list_items(user_id)
        return self.calculator.calculate(
            [(item.unit_price, item.quantity) for item in items]
        )

    def add_item(self, user_id: int, product_id: int, quantity: int) -> None:
        quantity = validate_quantity(quantity)
        product = self.catalog.get_product(product_id)
        if not product.is_active:
            raise ValidationError("Этот товар скрыт и недоступен для заказа")
        existing = self.db.query_one(
            """
            SELECT id, quantity
            FROM cart_items
            WHERE user_id = %s AND product_id = %s
            """,
            (user_id, product_id),
        )
        current = int(existing["quantity"]) if existing else 0
        new_quantity = current + quantity
        if new_quantity > 99:
            raise ValidationError("В корзине не больше 99 штук одного товара")
        if new_quantity > product.stock:
            raise StockError(
                f"Недостаточно товара «{product.name}». Доступно: {product.stock} шт."
            )
        if existing:
            self.db.execute(
                "UPDATE cart_items SET quantity = %s WHERE id = %s",
                (new_quantity, existing["id"]),
            )
            return
        self.db.insert(
            """
            INSERT INTO cart_items (user_id, product_id, quantity)
            VALUES (%s, %s, %s)
            """,
            (user_id, product_id, new_quantity),
        )

    def update_quantity(self, user_id: int, product_id: int, quantity: int) -> None:
        quantity = validate_quantity(quantity)
        product = self.catalog.get_product(product_id)
        existing = self.db.query_one(
            """
            SELECT id FROM cart_items
            WHERE user_id = %s AND product_id = %s
            """,
            (user_id, product_id),
        )
        if existing is None:
            raise NotFoundError("Позиции нет в корзине")
        if quantity > product.stock:
            raise StockError(
                f"Недостаточно товара «{product.name}». Доступно: {product.stock} шт."
            )
        self.db.execute(
            "UPDATE cart_items SET quantity = %s WHERE id = %s",
            (quantity, existing["id"]),
        )

    def remove_item(self, user_id: int, product_id: int) -> None:
        deleted = self.db.execute(
            "DELETE FROM cart_items WHERE user_id = %s AND product_id = %s",
            (user_id, product_id),
        )
        if deleted == 0:
            raise NotFoundError("Позиции нет в корзине")

    def clear(self, user_id: int) -> None:
        self.db.execute("DELETE FROM cart_items WHERE user_id = %s", (user_id,))


class OrderService:
    """Оформление заказов, статусы и отмена."""

    def __init__(self, db: Database) -> None:
        self.db = db
        self.calculator = OrderCalculator()

    def checkout(self, user_id: int, address: str, comment: str = "") -> Order:
        address = validate_address(address)
        comment = validate_comment(comment)
        if self.db.query_one("SELECT id FROM users WHERE id = %s", (user_id,)) is None:
            raise NotFoundError("Пользователь не найден")
        with self.db.session() as (connection, cursor):
            cursor.execute(
                """
                SELECT ci.quantity, p.id AS product_id, p.name, p.price,
                       p.stock, p.is_active
                FROM cart_items ci
                JOIN products p ON p.id = ci.product_id
                WHERE ci.user_id = %s
                ORDER BY p.name
                """,
                (user_id,),
            )
            rows = cursor.fetchall()
            if not rows:
                raise ValidationError("Корзина пуста")
            lines: list[tuple[float, int]] = []
            for row in rows:
                if not row["is_active"]:
                    raise ValidationError(f"Товар «{row['name']}» недоступен для заказа")
                if int(row["quantity"]) > int(row["stock"]):
                    raise StockError(
                        f"Недостаточно товара «{row['name']}». "
                        f"Доступно: {row['stock']} шт."
                    )
                lines.append((float(row["price"]), int(row["quantity"])))
            cost = self.calculator.calculate(lines)
            created_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            cursor.execute(
                """
                INSERT INTO orders (
                    user_id, status, delivery_address, comment,
                    subtotal, discount, delivery_cost, total, created_at
                ) VALUES (%s, 'new', %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    user_id,
                    address,
                    comment,
                    cost.subtotal,
                    cost.discount,
                    cost.delivery,
                    cost.total,
                    created_at,
                ),
            )
            order_id = int(cursor.lastrowid)
            for row in rows:
                quantity = int(row["quantity"])
                unit_price = round(float(row["price"]), 2)
                line_total = round(unit_price * quantity, 2)
                cursor.execute(
                    """
                    INSERT INTO order_items (
                        order_id, product_id, product_name,
                        unit_price, quantity, line_total
                    ) VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        order_id,
                        row["product_id"],
                        row["name"],
                        unit_price,
                        quantity,
                        line_total,
                    ),
                )
                cursor.execute(
                    "UPDATE products SET stock = stock - %s WHERE id = %s",
                    (quantity, row["product_id"]),
                )
            cursor.execute(
                "DELETE FROM cart_items WHERE user_id = %s",
                (user_id,),
            )
        return self.get_order(order_id)

    def get_order(self, order_id: int) -> Order:
        row = self._select_one(order_id)
        if row is None:
            raise NotFoundError("Заказ не найден")
        return self._order_from_row(row, with_items=True)

    def list_orders(
        self,
        user_id: int | None = None,
        status: str | None = None,
        search: str = "",
        sort: str = "new",
    ) -> list[Order]:
        if status is not None and status not in ORDER_STATUSES:
            raise ValidationError("Неизвестный статус")
        if sort not in ORDER_SORTS:
            raise ValidationError("Неизвестный способ сортировки")
        search = validate_search(search)
        clauses = ["1 = 1"]
        params: list[object] = []
        if user_id is not None:
            clauses.append("o.user_id = %s")
            params.append(user_id)
        if status:
            clauses.append("o.status = %s")
            params.append(status)
        rows = self.db.query(
            f"""
            SELECT o.id, o.user_id, o.status, o.delivery_address, o.comment,
                   o.subtotal, o.discount, o.delivery_cost, o.total, o.created_at,
                   u.full_name AS customer_name
            FROM orders o
            JOIN users u ON u.id = o.user_id
            WHERE {' AND '.join(clauses)}
            """,
            tuple(params),
        )
        orders = [self._order_from_row(row, with_items=False) for row in rows]
        if search:
            needle = search.casefold()
            orders = [
                order
                for order in orders
                if needle in str(order.id)
                or needle in order.customer_name.casefold()
                or needle in order.delivery_address.casefold()
            ]
        return self._sort_orders(orders, sort)

    def set_status(self, order_id: int, status: str, actor: User) -> Order:
        if status not in ORDER_STATUSES:
            raise ValidationError("Неизвестный статус")
        order = self.get_order(order_id)
        if not actor.is_admin and order.user_id != actor.id:
            raise AuthError("Недостаточно прав для изменения заказа")
        if status == "cancelled":
            return self.cancel(order_id, actor)
        if not actor.is_admin:
            raise AuthError("Покупатель может только отменить заказ")
        if order.status == "cancelled":
            raise ValidationError("Отменённый заказ нельзя вернуть в работу")
        self.db.execute(
            "UPDATE orders SET status = %s WHERE id = %s",
            (status, order_id),
        )
        return self.get_order(order_id)

    def cancel(self, order_id: int, actor: User) -> Order:
        order = self.get_order(order_id)
        if not actor.is_admin and order.user_id != actor.id:
            raise AuthError("Нельзя отменить чужой заказ")
        if order.status not in ("new", "assembling"):
            raise ValidationError("Отменить можно только новый заказ или заказ в сборке")
        with self.db.session() as (connection, cursor):
            cursor.execute(
                "SELECT product_id, quantity FROM order_items WHERE order_id = %s",
                (order_id,),
            )
            items = cursor.fetchall()
            for item in items:
                cursor.execute(
                    "UPDATE products SET stock = stock + %s WHERE id = %s",
                    (item["quantity"], item["product_id"]),
                )
            cursor.execute(
                "UPDATE orders SET status = 'cancelled' WHERE id = %s",
                (order_id,),
            )
        return self.get_order(order_id)

    def customer_overview(self, user_id: int) -> dict:
        row = self.db.query_one(
            """
            SELECT COUNT(*) AS orders_count,
                   COALESCE(SUM(CASE WHEN status != 'cancelled' THEN total ELSE 0 END), 0) AS spent
            FROM orders
            WHERE user_id = %s
            """,
            (user_id,),
        )
        cart = self.db.query_one(
            """
            SELECT COALESCE(SUM(quantity), 0) AS items
            FROM cart_items
            WHERE user_id = %s
            """,
            (user_id,),
        )
        return {
            "orders_count": int(row["orders_count"]) if row else 0,
            "spent": round(float(row["spent"]), 2) if row else 0.0,
            "cart_items": int(cart["items"]) if cart else 0,
        }

    def _select_one(self, order_id: int) -> dict | None:
        return self.db.query_one(
            """
            SELECT o.id, o.user_id, o.status, o.delivery_address, o.comment,
                   o.subtotal, o.discount, o.delivery_cost, o.total, o.created_at,
                   u.full_name AS customer_name
            FROM orders o
            JOIN users u ON u.id = o.user_id
            WHERE o.id = %s
            """,
            (order_id,),
        )

    def _load_items(self, order_id: int) -> list[OrderItem]:
        rows = self.db.query(
            """
            SELECT id, product_id, product_name, unit_price, quantity, line_total
            FROM order_items
            WHERE order_id = %s
            ORDER BY id
            """,
            (order_id,),
        )
        return [
            OrderItem(
                id=int(row["id"]),
                product_id=int(row["product_id"]),
                product_name=row["product_name"],
                unit_price=round(float(row["unit_price"]), 2),
                quantity=int(row["quantity"]),
                line_total=round(float(row["line_total"]), 2),
            )
            for row in rows
        ]

    def _order_from_row(self, row: dict, with_items: bool) -> Order:
        return Order(
            id=int(row["id"]),
            user_id=int(row["user_id"]),
            customer_name=row.get("customer_name", ""),
            status=row["status"],
            delivery_address=row["delivery_address"],
            comment=row["comment"] or "",
            subtotal=round(float(row["subtotal"]), 2),
            discount=round(float(row["discount"]), 2),
            delivery_cost=round(float(row["delivery_cost"]), 2),
            total=round(float(row["total"]), 2),
            created_at=row["created_at"],
            items=self._load_items(int(row["id"])) if with_items else [],
        )

    def _sort_orders(self, orders: list[Order], sort: str) -> list[Order]:
        if sort == "old":
            return sorted(orders, key=lambda item: item.created_at)
        if sort == "total_desc":
            return sorted(orders, key=lambda item: item.total, reverse=True)
        if sort == "total_asc":
            return sorted(orders, key=lambda item: item.total)
        return sorted(orders, key=lambda item: item.created_at, reverse=True)