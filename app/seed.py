from __future__ import annotations

from app.database import Database
from app.services import AuthService, CartService, CatalogService, OrderService

PRODUCTS = (
    {
        "key": "headphones",
        "category": "Электроника",
        "name": "Беспроводные наушники WaveSound",
        "description": "Наушники с шумоподавлением и запасом работы до 30 часов без подзарядки.",
        "price": 4990,
        "stock": 19,
        "image": "assets/products/headphones.jpg",
    },
    {
        "key": "smartphone",
        "category": "Электроника",
        "name": "Смартфон Nova X 128 ГБ",
        "description": "Смартфон с экраном 6,5 дюйма и памятью 128 ГБ для учёбы и повседневных задач.",
        "price": 34990,
        "stock": 8,
        "image": "assets/products/smartphone.jpg",
    },
    {
        "key": "laptop",
        "category": "Электроника",
        "name": "Ноутбук StudyBook 15",
        "description": "Лёгкий ноутбук 15 дюймов для учёбы, документов и видеозвонков.",
        "price": 62990,
        "stock": 5,
        "image": "assets/products/laptop.jpg",
    },
    {
        "key": "keyboard",
        "category": "Электроника",
        "name": "Клавиатура механическая KeyForge",
        "description": "Компактная механическая клавиатура с тихим ходом клавиш.",
        "price": 5490,
        "stock": 16,
        "image": "assets/products/keyboard.jpg",
    },
    {
        "key": "mouse",
        "category": "Электроника",
        "name": "Мышь беспроводная SwiftMouse",
        "description": "Беспроводная мышь с точным сенсором и бесшумными кнопками.",
        "price": 2490,
        "stock": 3,
        "image": "assets/products/mouse.jpg",
    },
    {
        "key": "backpack",
        "category": "Одежда и обувь",
        "name": "Рюкзак городской UrbanPack",
        "description": "Городской рюкзак для ноутбука до 15 дюймов и ежедневных вещей.",
        "price": 3290,
        "stock": 22,
        "image": "assets/products/backpack.jpg",
    },
    {
        "key": "sneakers",
        "category": "Одежда и обувь",
        "name": "Кроссовки беговые RunLite",
        "description": "Лёгкие беговые кроссовки для тренировок и ежедневных прогулок.",
        "price": 6990,
        "stock": 12,
        "image": "assets/products/sneakers.jpg",
    },
    {
        "key": "hoodie",
        "category": "Одежда и обувь",
        "name": "Худи хлопковое Basic",
        "description": "Плотное хлопковое худи свободного кроя, цвет шалфей.",
        "price": 3990,
        "stock": 20,
        "image": "assets/products/hoodie.jpg",
    },
    {
        "key": "kettle",
        "category": "Для дома",
        "name": "Чайник электрический HomeBoil",
        "description": "Электрический чайник объёмом 1,7 л с автоотключением при закипании.",
        "price": 2790,
        "stock": 16,
        "image": "assets/products/kettle.jpg",
    },
    {
        "key": "lamp",
        "category": "Для дома",
        "name": "Лампа настольная Luma",
        "description": "Настольная лампа с тёплым светом для рабочего стола.",
        "price": 2190,
        "stock": 11,
        "image": "assets/products/lamp.jpg",
    },
)


def seed_database(db: Database) -> None:
    """Заполняет пустую базу учебными данными."""
    catalog = CatalogService(db)
    auth = AuthService(db)
    cart = CartService(db)
    orders = OrderService(db)

    categories = {
        name: catalog.add_category(name).id
        for name in ("Электроника", "Одежда и обувь", "Для дома")
    }
    products = {}
    for item in PRODUCTS:
        product = catalog.add_product(
            category_id=categories[item["category"]],
            name=item["name"],
            description=item["description"],
            price=item["price"],
            stock=item["stock"],
            image_path=item["image"],
        )
        products[item["key"]] = product

    admin = auth.register(
        "Хомедова Фазилатбону Ахроржоновна",
        "admin@shop.local",
        "+7 (900) 100-00-01",
        "Admin123",
        role="admin",
        avatar_path="assets/avatars/admin.png",
    )
    anna = auth.register(
        "Соколова Анна Сергеевна",
        "anna@shop.local",
        "89001112233",
        "User12345",
        avatar_path="assets/avatars/anna.png",
    )
    ilya = auth.register(
        "Орлов Илья Олегович",
        "ilya@shop.local",
        "+7 900 222 33 44",
        "User12345",
        avatar_path="assets/avatars/ilya.png",
    )
    maria = auth.register(
        "Белова Мария Павловна",
        "maria@shop.local",
        "8 (900) 333-44-55",
        "User12345",
        avatar_path="assets/avatars/maria.png",
    )
    del admin

    def place(user_id: int, lines: list[tuple[str, int]], address: str, comment: str, status: str, created_at: str) -> None:
        for key, quantity in lines:
            cart.add_item(user_id, products[key].id, quantity)
        order = orders.checkout(user_id, address, comment)
        db.execute(
            "UPDATE orders SET status = ?, created_at = ? WHERE id = ?",
            (status, created_at, order.id),
        )

    place(
        anna.id,
        [("laptop", 1)],
        "г. Тверь, ул. Советская, д. 10, кв. 5",
        "Позвоните за час до доставки",
        "completed",
        "2026-12-02 14:15:00",
    )
    place(
        ilya.id,
        [("keyboard", 1), ("sneakers", 1)],
        "г. Тверь, проспект Чайковского, д. 19",
        "",
        "shipped",
        "2026-12-09 16:40:00",
    )
    place(
        maria.id,
        [("headphones", 1)],
        "г. Тверь, ул. Вагжанова, д. 8, кв. 42",
        "Домофон не работает, позвоните",
        "new",
        "2026-12-13 19:05:00",
    )
    cart.add_item(maria.id, products["lamp"].id, 1)
    cart.add_item(maria.id, products["sneakers"].id, 1)
