CREATE DATABASE IF NOT EXISTS internet_shop
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE internet_shop;


CREATE TABLE users (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    full_name       VARCHAR(150) NOT NULL,
    email           VARCHAR(150) NOT NULL UNIQUE,
    phone           VARCHAR(30)  NOT NULL,
    password_hash   VARCHAR(255) NOT NULL,
    role            ENUM('admin', 'customer') NOT NULL,
    avatar_path     VARCHAR(255) NOT NULL DEFAULT 'assets/avatars/default.png',
    created_at      DATETIME NOT NULL
) ENGINE=InnoDB;

CREATE TABLE categories (
    id    INT AUTO_INCREMENT PRIMARY KEY,
    name  VARCHAR(100) NOT NULL UNIQUE
) ENGINE=InnoDB;

CREATE TABLE products (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    category_id   INT NOT NULL,
    name          VARCHAR(200) NOT NULL,
    description   TEXT NOT NULL,
    price         DECIMAL(10,2) NOT NULL,
    stock         INT NOT NULL,
    image_path    VARCHAR(255) NOT NULL,
    is_active     TINYINT(1) NOT NULL DEFAULT 1,
    FOREIGN KEY (category_id) REFERENCES categories(id)
) ENGINE=InnoDB;

CREATE TABLE cart_items (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    user_id     INT NOT NULL,
    product_id  INT NOT NULL,
    quantity    INT NOT NULL,
    UNIQUE KEY uq_cart_user_product (user_id, product_id),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(id)
) ENGINE=InnoDB;

CREATE TABLE orders (
    id                INT AUTO_INCREMENT PRIMARY KEY,
    user_id           INT NOT NULL,
    status            ENUM('new', 'assembling', 'shipped', 'completed', 'cancelled') NOT NULL,
    delivery_address  VARCHAR(255) NOT NULL,
    comment           VARCHAR(500) NOT NULL DEFAULT '',
    subtotal          DECIMAL(10,2) NOT NULL,
    discount          DECIMAL(10,2) NOT NULL,
    delivery_cost     DECIMAL(10,2) NOT NULL,
    total             DECIMAL(10,2) NOT NULL,
    created_at        DATETIME NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB;

CREATE TABLE order_items (
    id            INT AUTO_INCREMENT PRIMARY KEY,
    order_id      INT NOT NULL,
    product_id    INT NOT NULL,
    product_name  VARCHAR(200) NOT NULL,
    unit_price    DECIMAL(10,2) NOT NULL,
    quantity      INT NOT NULL,
    line_total    DECIMAL(10,2) NOT NULL,
    FOREIGN KEY (order_id) REFERENCES orders(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(id)
) ENGINE=InnoDB;



INSERT INTO users (id, full_name, email, phone, password_hash, role, avatar_path, created_at) VALUES
(1, 'Хомедова Фазилатбону Ахроржоновна', 'admin@shop.local', '+7 (900) 100-00-01',
 '8c831aa43b089960ff0a1d881aa29cb0$a89289966fcf2f844b24c1196bdf987c2ae1a347f32627393432e5b2fa91956a',
 'admin', 'assets/avatars/admin.png', '2026-12-14 16:31:15'),
(2, 'Соколова Анна Сергеевна', 'anna@shop.local', '+7 (900) 111-22-33',
 'a1587b17158d0e2222a89816813585f3$e1cfc1a788b645f6e453dd12f79f9ff87eb5e9c25bd10703edcbd24f52837414',
 'customer', 'assets/avatars/anna.png', '2026-12-14 16:31:15'),
(3, 'Орлов Илья Олегович', 'ilya@shop.local', '+7 (900) 222-33-44',
 '6582f5712eb862cdd664d2ff8682c3c4$f1a29b2cee9211ade83cc3bb59b87f706eb0d8eba05d6b3090e9d521d4a6f8cf',
 'customer', 'assets/avatars/ilya.png', '2026-12-14 16:31:15'),
(4, 'Белова Мария Павловна', 'maria@shop.local', '+7 (900) 333-44-55',
 'f6bd7ed3041893c4e12390c66bb1d7ad$b459e5dee10f84b3dd51b76185e8d4f131a120b755e82dd8b1d295ec46419fff',
 'customer', 'assets/avatars/maria.png', '2026-12-14 16:31:15');

INSERT INTO categories (id, name) VALUES
(1, 'Электроника'),
(2, 'Одежда и обувь'),
(3, 'Для дома');

INSERT INTO products (id, category_id, name, description, price, stock, image_path, is_active) VALUES
(1, 1, 'Беспроводные наушники WaveSound', 'Наушники с шумоподавлением и запасом работы до 30 часов без подзарядки.', 4990.00, 18, 'assets/products/headphones.jpg', 1),
(2, 1, 'Смартфон Nova X 128 ГБ', 'Смартфон с экраном 6,5 дюйма и памятью 128 ГБ для учёбы и повседневных задач.', 34990.00, 8, 'assets/products/smartphone.jpg', 1),
(3, 1, 'Ноутбук StudyBook 15', 'Лёгкий ноутбук 15 дюймов для учёбы, документов и видеозвонков.', 62990.00, 4, 'assets/products/laptop.jpg', 1),
(4, 1, 'Клавиатура механическая KeyForge', 'Компактная механическая клавиатура с тихим ходом клавиш.', 5490.00, 15, 'assets/products/keyboard.jpg', 1),
(5, 1, 'Мышь беспроводная SwiftMouse', 'Беспроводная мышь с точным сенсором и бесшумными кнопками.', 2490.00, 3, 'assets/products/mouse.jpg', 1),
(6, 2, 'Рюкзак городской UrbanPack', 'Городской рюкзак для ноутбука до 15 дюймов и ежедневных вещей.', 3290.00, 22, 'assets/products/backpack.jpg', 1),
(7, 2, 'Кроссовки беговые RunLite', 'Лёгкие беговые кроссовки для тренировок и ежедневных прогулок.', 6990.00, 11, 'assets/products/sneakers.jpg', 1),
(8, 2, 'Худи хлопковое Basic', 'Плотное хлопковое худи свободного кроя, цвет шалфей.', 3990.00, 20, 'assets/products/hoodie.jpg', 1),
(9, 3, 'Чайник электрический HomeBoil', 'Электрический чайник объёмом 1,7 л с автоотключением при закипании.', 2790.00, 16, 'assets/products/kettle.jpg', 1),
(10, 3, 'Лампа настольная Luma', 'Настольная лампа с тёплым светом для рабочего стола.', 2190.00, 11, 'assets/products/lamp.jpg', 1);

INSERT INTO cart_items (id, user_id, product_id, quantity) VALUES
(5, 4, 10, 1),
(6, 4, 7, 1);

INSERT INTO orders (id, user_id, status, delivery_address, comment, subtotal, discount, delivery_cost, total, created_at) VALUES
(1, 2, 'completed', 'г. Тверь, ул. Советская, д. 10, кв. 5', 'Позвоните за час до доставки', 62990.00, 6299.00, 0.00, 56691.00, '2026-12-02 14:15:00'),
(2, 3, 'shipped', 'г. Тверь, проспект Чайковского, д. 19', '', 12480.00, 624.00, 0.00, 11856.00, '2026-12-09 16:40:00'),
(3, 4, 'new', 'г. Тверь, ул. Вагжанова, д. 8, кв. 42', 'Домофон не работает, позвоните', 4990.00, 0.00, 350.00, 5340.00, '2026-12-13 19:05:00');

INSERT INTO order_items (id, order_id, product_id, product_name, unit_price, quantity, line_total) VALUES
(1, 1, 3, 'Ноутбук StudyBook 15', 62990.00, 1, 62990.00),
(2, 2, 4, 'Клавиатура механическая KeyForge', 5490.00, 1, 5490.00),
(3, 2, 7, 'Кроссовки беговые RunLite', 6990.00, 1, 6990.00),
(4, 3, 1, 'Беспроводные наушники WaveSound', 4990.00, 1, 4990.00);