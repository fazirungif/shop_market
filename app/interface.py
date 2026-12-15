from __future__ import annotations
import shutil
import traceback
import uuid
from datetime import datetime
from pathlib import Path
import customtkinter as ctk
from PIL import Image, ImageOps, ImageTk
from tkinter import filedialog, messagebox
from app import ASSETS_DIR, ROOT
from app.database import Database
from app.exceptions import AppError
from app.models import ORDER_SORTS, PRODUCT_SORTS, STATUS_TITLES, Order, Product, User
from app.services import (
    AuthService,
    CartService,
    CatalogService,
    OrderCalculator,
    OrderService,
    shop_stats,
)

COLORS = {
    "sidebar": "#C2185B",
    "sidebar_hover": "#AD1457",
    "accent": "#F06292",
    "accent_hover": "#EC407A",
    "bg": "#FFF0F5",
    "card": "#FFFFFF",
    "text": "#4A148C",
    "muted": "#AB47BC",
    "danger": "#E91E63",
    "line": "#F8BBD9",
}

STATUS_COLORS = {
    "new": "#EC407A",
    "assembling": "#AB47BC",
    "shipped": "#7E57C2",
    "completed": "#26A69A",
    "cancelled": "#E91E63",
}

RESAMPLE = getattr(getattr(Image, "Resampling", Image), "LANCZOS")


def format_money(value: float) -> str:
    negative = value < 0
    whole, fraction = f"{abs(value):.2f}".split(".")
    grouped = f"{int(whole):,}".replace(",", " ")
    sign = "−" if negative else ""
    return f"{sign}{grouped},{fraction} ₽"


def format_datetime(value: str) -> str:
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return value
    return parsed.strftime("%d.%m.%Y %H:%M")


def pricing_rules() -> str:
    calc = OrderCalculator
    low_rate = int(calc.DISCOUNTS[1][1] * 100)
    high_rate = int(calc.DISCOUNTS[0][1] * 100)
    return (
        f"Сумма товаров = цена × количество.\n"
        f"Скидка {low_rate}% от {format_money(calc.DISCOUNTS[1][0])}.\n"
        f"Скидка {high_rate}% от {format_money(calc.DISCOUNTS[0][0])}.\n"
        f"Доставка {format_money(calc.DELIVERY_FEE)}, "
        f"бесплатно от {format_money(calc.FREE_DELIVERY_FROM)}.\n"
        "Итог = сумма − скидка + доставка."
    )


def accent_button(master, text: str, command, **kwargs):
    options = {
        "fg_color": COLORS["accent"],
        "hover_color": COLORS["accent_hover"],
        "text_color": "white",
        "height": 36,
        "corner_radius": 10,
    }
    options.update(kwargs)
    return ctk.CTkButton(master, text=text, command=command, **options)


class ImageCache:
    """Кэш фотографий товаров и аватаров."""

    def __init__(self) -> None:
        self._cache: dict[tuple[str, tuple[int, int]], ctk.CTkImage] = {}

    def get(self, path: str, size: tuple[int, int]) -> ctk.CTkImage:
        key = (path, size)
        if key in self._cache:
            return self._cache[key]
        image = self._open(path, size)
        photo = ctk.CTkImage(light_image=image, dark_image=image, size=size)
        self._cache[key] = photo
        return photo

    def _open(self, path: str, size: tuple[int, int]) -> Image.Image:
        root = ROOT.resolve()
        full = (root / path).resolve() if path else root
        allowed = full == root or root in full.parents
        if allowed and full.is_file():
            try:
                image = Image.open(full).convert("RGBA")
                return ImageOps.fit(image, size, RESAMPLE)
            except OSError:
                pass
        return Image.new("RGBA", size, (226, 232, 240, 255))


class ShopApp(ctk.CTk):
    """Главное окно программы."""

    def __init__(self) -> None:
        super().__init__()
        self.title("Система управления интернет-магазином")
        self.geometry("1180x760")
        self.minsize(1040, 680)
        self.db = Database()
        self.db.initialize()
        self.auth = AuthService(self.db)
        self.catalog = CatalogService(self.db)
        self.cart_service = CartService(self.db)
        self.order_service = OrderService(self.db)
        self.images = ImageCache()
        self.user: User | None = None
        self.section = "overview"
        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        self.catalog_list = None
        self.orders_list = None
        self.products_list = None
        self.users_list = None
        self._load_icon()
        self._center()
        self.show_login()

    def _load_icon(self) -> None:
        logo = ROOT / "assets" / "logo.png"
        if not logo.is_file():
            return
        try:
            icon = ImageTk.PhotoImage(Image.open(logo))
            self.iconphoto(True, icon)
            self._icon_ref = icon
        except Exception:
            return

    def _center(self) -> None:
        self.update_idletasks()
        width, height = 1180, 760
        x = max((self.winfo_screenwidth() - width) // 2, 0)
        y = max((self.winfo_screenheight() - height) // 2, 0)
        self.geometry(f"{width}x{height}+{x}+{y}")

    def _reset(self) -> None:
        self.unbind("<Return>")
        for child in self.winfo_children():
            child.destroy()

    def _guard(self, action, parent=None):
        parent = parent or self
        try:
            return True, action()
        except AppError as error:
            messagebox.showwarning("Проверьте данные", str(error), parent=parent)
        except Exception as error:
            traceback.print_exc()
            messagebox.showerror(
                "Ошибка",
                f"Непредвиденная ошибка:\n{error}",
                parent=parent,
            )
        return False, None

    def show_login(self) -> None:
        self.user = None
        self._reset()
        self.configure(fg_color=COLORS["sidebar"])
        holder = ctk.CTkFrame(self, fg_color="transparent")
        holder.place(relx=0.5, rely=0.5, anchor="center")
        card = ctk.CTkFrame(holder, fg_color=COLORS["card"], corner_radius=20)
        card.pack()
        logo = ROOT / "assets" / "logo.png"
        if logo.is_file():
            ctk.CTkLabel(
                card,
                text="",
                image=self.images.get("assets/logo.png", (72, 72)),
            ).pack(pady=(22, 6))
        ctk.CTkLabel(
            card,
            text="Интернет-магазин",
            font=ctk.CTkFont(size=26, weight="bold"),
            text_color=COLORS["text"],
        ).pack(padx=36)
        ctk.CTkLabel(
            card,
            text="Система управления  ·  УП.01, вариант 11",
            text_color=COLORS["muted"],
        ).pack(pady=(0, 10))
        self.mode_switch = ctk.CTkSegmentedButton(
            card,
            values=["Вход", "Регистрация"],
            command=self._switch_auth,
            selected_color=COLORS["accent"],
            selected_hover_color=COLORS["accent_hover"],
        )
        self.mode_switch.pack(fill="x", padx=24, pady=(4, 8))
        self.mode_switch.set("Вход")
        self.auth_slot = ctk.CTkFrame(card, fg_color="transparent")
        self.auth_slot.pack(fill="x", padx=24, pady=4)
        self.login_box = ctk.CTkFrame(self.auth_slot, fg_color="transparent")
        self.register_box = ctk.CTkFrame(self.auth_slot, fg_color="transparent")
        self.login_email = self._field(self.login_box, "Email")
        self.login_password = self._field(self.login_box, "Пароль", secret=True)
        accent_button(self.login_box, "Войти", self.submit_login).pack(fill="x", pady=(8, 4))
        self.reg_name = self._field(self.register_box, "ФИО")
        self.reg_email = self._field(self.register_box, "Email")
        self.reg_phone = self._field(self.register_box, "Телефон +7 (900) 123-45-67")
        self.reg_password = self._field(self.register_box, "Пароль", secret=True)
        self.reg_confirm = self._field(self.register_box, "Повторите пароль", secret=True)
        accent_button(self.register_box, "Создать аккаунт", self.submit_register).pack(
            fill="x", pady=(8, 4)
        )
        self._switch_auth("Вход")
        ctk.CTkLabel(
            card,
            text=(
                "Администратор: admin@shop.local   пароль Admin12345\n"
                "Покупатель: maria@shop.local   пароль User12345"
            ),
            text_color=COLORS["muted"],
            justify="left",
        ).pack(padx=24, pady=(8, 18))
        self.bind("<Return>", self._on_enter)

    def _field(self, master, placeholder: str, secret: bool = False) -> ctk.CTkEntry:
        entry = ctk.CTkEntry(
            master,
            placeholder_text=placeholder,
            show="*" if secret else "",
            height=38,
            width=360,
        )
        entry.pack(fill="x", pady=4)
        return entry

    def _switch_auth(self, value: str) -> None:
        if not hasattr(self, "login_box"):
            return
        self.login_box.pack_forget()
        self.register_box.pack_forget()
        box = self.login_box if value == "Вход" else self.register_box
        box.pack(fill="x")

    def _on_enter(self, _event) -> None:
        if self.user is not None or not hasattr(self, "mode_switch"):
            return
        if self.mode_switch.get() == "Регистрация":
            self.submit_register()
        else:
            self.submit_login()

    def submit_login(self) -> None:
        ok, user = self._guard(
            lambda: self.auth.login(self.login_email.get(), self.login_password.get())
        )
        if ok and user is not None:
            self.user = user
            self.show_shell()

    def submit_register(self) -> None:
        if self.reg_password.get() != self.reg_confirm.get():
            messagebox.showwarning("Проверьте данные", "Пароли не совпадают", parent=self)
            return
        ok, user = self._guard(
            lambda: self.auth.register(
                self.reg_name.get(),
                self.reg_email.get(),
                self.reg_phone.get(),
                self.reg_password.get(),
            )
        )
        if ok and user is not None:
            self.user = user
            self.show_shell()

    def show_shell(self, section: str = "overview") -> None:
        self._reset()
        self.configure(fg_color=COLORS["bg"])
        self.sidebar = ctk.CTkFrame(
            self, width=250, corner_radius=0, fg_color=COLORS["sidebar"]
        )
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)
        self.content = ctk.CTkFrame(self, fg_color=COLORS["bg"], corner_radius=0)
        self.content.pack(side="left", fill="both", expand=True)
        self.nav_buttons = {}
        self._build_sidebar()
        self.navigate(section)

    def _build_sidebar(self) -> None:
        bottom = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=12, pady=16)
        user_row = ctk.CTkFrame(bottom, fg_color="transparent")
        user_row.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(
            user_row,
            text="",
            image=self.images.get(self.user.avatar_path, (42, 42)),
        ).pack(side="left", padx=(4, 8))
        text_box = ctk.CTkFrame(user_row, fg_color="transparent")
        text_box.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            text_box,
            text=self.user.full_name,
            text_color="white",
            anchor="w",
            justify="left",
            wraplength=150,
            font=ctk.CTkFont(size=13, weight="bold"),
        ).pack(anchor="w")
        role = "Администратор" if self.user.is_admin else "Покупатель"
        ctk.CTkLabel(text_box, text=role, text_color="#B7C6D2", anchor="w").pack(anchor="w")
        ctk.CTkButton(
            bottom,
            text="Выйти",
            command=self.show_login,
            fg_color="transparent",
            hover_color=COLORS["sidebar_hover"],
            text_color="white",
            anchor="w",
            height=36,
        ).pack(fill="x")
        head = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        head.pack(fill="x", padx=16, pady=(18, 8))
        if (ROOT / "assets" / "logo.png").is_file():
            ctk.CTkLabel(head, text="", image=self.images.get("assets/logo.png", (42, 42))).pack(
                side="left", padx=(0, 8)
            )
        titles = ctk.CTkFrame(head, fg_color="transparent")
        titles.pack(side="left", fill="x")
        ctk.CTkLabel(
            titles,
            text="Магазин",
            text_color="white",
            font=ctk.CTkFont(size=18, weight="bold"),
            anchor="w",
        ).pack(anchor="w")
        ctk.CTkLabel(
            titles,
            text="УП.01 · вариант 11",
            text_color="#9FB3C2",
            anchor="w",
        ).pack(anchor="w")
        items = [
            ("overview", "Обзор"),
            ("catalog", "Каталог"),
            ("cart", "Корзина"),
            ("orders", "Заказы"),
        ]
        if self.user.is_admin:
            items.extend([("products", "Товары"), ("users", "Пользователи")])
        for name, title in items:
            button = ctk.CTkButton(
                self.sidebar,
                text=title,
                anchor="w",
                fg_color="transparent",
                hover_color=COLORS["sidebar_hover"],
                text_color="white",
                height=40,
                corner_radius=10,
                command=lambda section=name: self.navigate(section),
            )
            button.pack(fill="x", padx=12, pady=3)
            self.nav_buttons[name] = button

    def navigate(self, name: str) -> None:
        if name in {"products", "users"} and not self.user.is_admin:
            name = "overview"
        self.section = name
        screens = {
            "overview": self.build_overview,
            "catalog": self.build_catalog,
            "cart": self.build_cart,
            "orders": self.build_orders,
            "products": self.build_products,
            "users": self.build_users,
        }
        screens[name]()
        self._style_nav()
        self._update_badge()

    def _style_nav(self) -> None:
        for name, button in self.nav_buttons.items():
            if name == self.section:
                button.configure(
                    fg_color=COLORS["accent"],
                    hover_color=COLORS["accent_hover"],
                )
            else:
                button.configure(
                    fg_color="transparent",
                    hover_color=COLORS["sidebar_hover"],
                )

    def _update_badge(self) -> None:
        button = self.nav_buttons.get("cart")
        if button is None or self.user is None:
            return
        count = sum(item.quantity for item in self.cart_service.list_items(self.user.id))
        button.configure(text=f"Корзина ({count})" if count else "Корзина")

    def _clear_content(self) -> None:
        self.catalog_list = None
        self.orders_list = None
        self.products_list = None
        self.users_list = None
        for child in self.content.winfo_children():
            child.destroy()

    def _short_name(self) -> str:
        parts = self.user.full_name.split()
        if len(parts) > 1:
            return parts[1]
        return parts[0]

    def _header(self, title: str, subtitle: str) -> None:
        box = ctk.CTkFrame(self.content, fg_color="transparent")
        box.pack(fill="x", padx=22, pady=(16, 6))
        ctk.CTkLabel(
            box,
            text=title,
            font=ctk.CTkFont(size=26, weight="bold"),
            text_color=COLORS["text"],
            anchor="w",
        ).pack(anchor="w")
        ctk.CTkLabel(box, text=subtitle, text_color=COLORS["muted"], anchor="w").pack(anchor="w")

    def build_overview(self) -> None:
        self._clear_content()
        if self.user.is_admin:
            self._admin_overview()
        else:
            self._customer_overview()

    def _admin_overview(self) -> None:
        stats = shop_stats(self.db)
        self._header(
            f"Здравствуйте, {self._short_name()}",
            "Сводка по каталогу, заказам и остаткам",
        )
        self._stat_row(
            [
                ("Товары в каталоге", str(stats["products"]), "активные позиции"),
                ("Покупатели", str(stats["customers"]), "зарегистрированы"),
                ("Заказы", str(stats["orders"]), "кроме отменённых"),
                ("Выручка", format_money(stats["revenue"]), "по неотменённым заказам"),
            ]
        )
        self._rules_card()
        columns = ctk.CTkFrame(self.content, fg_color="transparent")
        columns.pack(fill="both", expand=True, padx=14, pady=8)
        left = ctk.CTkFrame(columns, fg_color=COLORS["card"], corner_radius=16)
        right = ctk.CTkFrame(columns, fg_color=COLORS["card"], corner_radius=16)
        left.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        right.pack(side="left", fill="both", expand=True, padx=8, pady=8)
        ctk.CTkLabel(
            left,
            text="Мало на складе",
            font=ctk.CTkFont(size=16, weight="bold"),
            anchor="w",
        ).pack(anchor="w", padx=16, pady=(14, 6))
        if stats["low_stock"]:
            for item in stats["low_stock"]:
                ctk.CTkLabel(
                    left,
                    text=f"{item['name']}  —  {item['stock']} шт.",
                    text_color=COLORS["danger"],
                    anchor="w",
                ).pack(anchor="w", padx=16, pady=2)
        else:
            ctk.CTkLabel(left, text="Все остатки больше 5 шт.", anchor="w").pack(
                anchor="w", padx=16
            )
        ctk.CTkLabel(
            right,
            text="Последние заказы",
            font=ctk.CTkFont(size=16, weight="bold"),
            anchor="w",
        ).pack(anchor="w", padx=16, pady=(14, 6))
        for order in self.order_service.list_orders()[:5]:
            ctk.CTkLabel(
                right,
                text=(
                    f"№{order.id}  {order.customer_name.split()[0]}  "
                    f"{order.status_title}  {format_money(order.total)}"
                ),
                anchor="w",
                text_color=COLORS["text"],
            ).pack(anchor="w", padx=16, pady=2)

    def _customer_overview(self) -> None:
        info = self.order_service.customer_overview(self.user.id)
        cost = self.cart_service.calculate(self.user.id)
        self._header(
            f"Здравствуйте, {self._short_name()}",
            "Каталог, корзина и ваши заказы",
        )
        self._stat_row(
            [
                ("В корзине", str(info["cart_items"]), format_money(cost.total)),
                ("Мои заказы", str(info["orders_count"]), "включая отменённые"),
                ("Сумма покупок", format_money(info["spent"]), "без отменённых заказов"),
            ]
        )
        self._rules_card()
        accent_button(
            self.content,
            "Перейти в каталог",
            lambda: self.navigate("catalog"),
            width=220,
        ).pack(anchor="w", padx=22, pady=8)

    def _stat_row(self, cards: list[tuple[str, str, str]]) -> None:
        row = ctk.CTkFrame(self.content, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=4)
        for title, value, note in cards:
            card = ctk.CTkFrame(row, fg_color=COLORS["card"], corner_radius=16)
            card.pack(side="left", fill="both", expand=True, padx=8, pady=6)
            ctk.CTkLabel(card, text=title, text_color=COLORS["muted"], anchor="w").pack(
                anchor="w", padx=16, pady=(12, 0)
            )
            ctk.CTkLabel(
                card,
                text=value,
                text_color=COLORS["text"],
                font=ctk.CTkFont(size=22, weight="bold"),
                anchor="w",
            ).pack(anchor="w", padx=16)
            ctk.CTkLabel(card, text=note, text_color=COLORS["muted"], anchor="w").pack(
                anchor="w", padx=16, pady=(0, 12)
            )

    def _rules_card(self) -> None:
        card = ctk.CTkFrame(self.content, fg_color=COLORS["card"], corner_radius=16)
        card.pack(fill="x", padx=22, pady=6)
        ctk.CTkLabel(
            card,
            text="Как считается стоимость заказа",
            font=ctk.CTkFont(size=16, weight="bold"),
            anchor="w",
        ).pack(anchor="w", padx=16, pady=(12, 4))
        ctk.CTkLabel(
            card,
            text=pricing_rules(),
            justify="left",
            anchor="w",
            text_color=COLORS["text"],
        ).pack(anchor="w", padx=16, pady=(0, 12))

    def build_catalog(self) -> None:
        self._clear_content()
        self._header("Каталог", "Поиск, фильтр по категории и сортировка")
        self.catalog_list = ctk.CTkScrollableFrame(self.content, fg_color="transparent")
        filters = ctk.CTkFrame(self.content, fg_color="transparent")
        filters.pack(fill="x", padx=18, pady=4)
        self.catalog_search = ctk.CTkEntry(filters, placeholder_text="Название или описание")
        self.catalog_search.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.catalog_search.bind("<KeyRelease>", lambda _e: self._render_catalog())
        names = ["Все категории"] + [item.name for item in self.catalog.list_categories()]
        self.category_box = ctk.CTkComboBox(
            filters,
            values=names,
            width=190,
            command=lambda _v: self._render_catalog(),
        )
        self.category_box.pack(side="left", padx=(0, 8))
        self.sort_box = ctk.CTkComboBox(
            filters,
            values=list(PRODUCT_SORTS.values()),
            width=180,
            command=lambda _v: self._render_catalog(),
        )
        self.sort_box.pack(side="left", padx=(0, 8))
        self.stock_check = ctk.CTkCheckBox(
            filters,
            text="В наличии",
            command=self._render_catalog,
        )
        self.stock_check.pack(side="left", padx=4)
        self.catalog_list.pack(fill="both", expand=True, padx=10, pady=8)
        self._render_catalog()

    def _render_catalog(self) -> None:
        if self.catalog_list is None or not self.catalog_list.winfo_exists():
            return
        for child in self.catalog_list.winfo_children():
            child.destroy()
        categories = {item.name: item.id for item in self.catalog.list_categories()}
        selected = self.category_box.get()
        category_id = None if selected in ("", "Все категории") else categories.get(selected)
        sort_key = {label: key for key, label in PRODUCT_SORTS.items()}.get(
            self.sort_box.get(),
            "name_asc",
        )
        ok, products = self._guard(
            lambda: self.catalog.list_products(
                search=self.catalog_search.get(),
                category_id=category_id,
                sort=sort_key,
                in_stock_only=bool(self.stock_check.get()),
            )
        )
        if not ok or not products:
            ctk.CTkLabel(
                self.catalog_list,
                text="Ничего не найдено",
                text_color=COLORS["muted"],
            ).pack(pady=30)
            return
        row = None
        for index, product in enumerate(products):
            if index % 3 == 0:
                row = ctk.CTkFrame(self.catalog_list, fg_color="transparent")
                row.pack(fill="x", anchor="w")
            self._product_card(row, product).pack(side="left", anchor="n", padx=8, pady=8)

    def _product_card(self, master, product: Product):
        card = ctk.CTkFrame(master, fg_color=COLORS["card"], corner_radius=16)
        ctk.CTkLabel(
            card,
            text="",
            image=self.images.get(product.image_path, (236, 150)),
        ).pack(padx=10, pady=(10, 6))
        ctk.CTkLabel(
            card,
            text=product.name,
            font=ctk.CTkFont(size=14, weight="bold"),
            wraplength=220,
            justify="left",
            anchor="w",
        ).pack(anchor="w", padx=12)
        ctk.CTkLabel(
            card,
            text=product.category_name,
            text_color=COLORS["muted"],
            anchor="w",
        ).pack(anchor="w", padx=12)
        ctk.CTkLabel(
            card,
            text=format_money(product.price),
            text_color=COLORS["accent"],
            font=ctk.CTkFont(size=16, weight="bold"),
            anchor="w",
        ).pack(anchor="w", padx=12, pady=(2, 0))
        stock_text = "Нет в наличии" if product.stock == 0 else f"В наличии: {product.stock} шт."
        ctk.CTkLabel(
            card,
            text=stock_text,
            text_color=COLORS["danger"] if product.stock <= 5 else COLORS["muted"],
            anchor="w",
        ).pack(anchor="w", padx=12)
        actions = ctk.CTkFrame(card, fg_color="transparent")
        actions.pack(fill="x", padx=10, pady=(6, 12))
        ctk.CTkButton(
            actions,
            text="Подробнее",
            width=100,
            height=34,
            fg_color=COLORS["line"],
            hover_color="#D5DBE1",
            text_color=COLORS["text"],
            command=lambda pid=product.id: self.open_product(pid),
        ).pack(side="left", padx=(0, 6))
        accent_button(
            actions,
            "Нет в наличии" if product.stock == 0 else "В корзину",
            lambda pid=product.id: self.add_to_cart(pid, 1),
            width=120,
            height=34,
            state="disabled" if product.stock == 0 else "normal",
        ).pack(side="left")
        return card

    def open_product(self, product_id: int) -> None:
        ok, product = self._guard(lambda: self.catalog.get_product(product_id))
        if not ok or product is None:
            return
        dialog = ctk.CTkToplevel(self)
        dialog.title(product.name)
        dialog.geometry("640x560")
        dialog.transient(self)
        dialog.grab_set()
        dialog.configure(fg_color=COLORS["bg"])
        body = ctk.CTkFrame(dialog, fg_color=COLORS["card"], corner_radius=16)
        body.pack(fill="both", expand=True, padx=16, pady=16)
        ctk.CTkLabel(body, text="", image=self.images.get(product.image_path, (280, 180))).pack(
            pady=(16, 8)
        )
        ctk.CTkLabel(
            body,
            text=product.name,
            font=ctk.CTkFont(size=20, weight="bold"),
            wraplength=560,
        ).pack(padx=16)
        ctk.CTkLabel(body, text=product.category_name, text_color=COLORS["muted"]).pack()
        ctk.CTkLabel(
            body,
            text=product.description,
            wraplength=560,
            justify="left",
        ).pack(padx=20, pady=8)
        ctk.CTkLabel(
            body,
            text=f"{format_money(product.price)}    остаток {product.stock} шт.",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["accent"],
        ).pack()
        qty = ctk.CTkEntry(body, width=80, justify="center")
        qty.insert(0, "1")
        qty.pack(pady=8)

        def add() -> None:
            self.add_to_cart(product.id, qty.get(), parent=dialog)

        accent_button(
            body,
            "Добавить в корзину",
            add,
            width=220,
            state="disabled" if product.stock == 0 else "normal",
        ).pack(pady=(0, 16))

    def add_to_cart(self, product_id: int, quantity, parent=None) -> None:
        ok, _ = self._guard(
            lambda: self.cart_service.add_item(self.user.id, product_id, quantity),
            parent=parent or self,
        )
        if ok:
            messagebox.showinfo("Корзина", "Товар добавлен в корзину", parent=parent or self)
            self._update_badge()

    def build_cart(self, address: str = "", comment: str = "") -> None:
        self._clear_content()
        self._header("Корзина", "Остаток списывается при оформлении заказа, не при добавлении")
        body = ctk.CTkFrame(self.content, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=12, pady=6)
        left = ctk.CTkScrollableFrame(body, fg_color="transparent")
        left.pack(side="left", fill="both", expand=True, padx=(8, 4))
        right = ctk.CTkFrame(body, fg_color=COLORS["card"], corner_radius=16, width=340)
        right.pack(side="right", fill="y", padx=(4, 8), pady=4)
        right.pack_propagate(False)
        items = self.cart_service.list_items(self.user.id)
        if not items:
            ctk.CTkLabel(left, text="Корзина пуста", text_color=COLORS["muted"]).pack(pady=24)
        for item in items:
            row = ctk.CTkFrame(left, fg_color=COLORS["card"], corner_radius=14)
            row.pack(fill="x", pady=6, padx=4)
            ctk.CTkLabel(row, text="", image=self.images.get(item.image_path, (72, 72))).pack(
                side="left", padx=10, pady=10
            )
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True, pady=8)
            ctk.CTkLabel(info, text=item.product_name, anchor="w", justify="left", wraplength=280).pack(
                anchor="w"
            )
            ctk.CTkLabel(
                info,
                text=f"{format_money(item.unit_price)}  ×  {item.quantity}  =  {format_money(item.line_total)}",
                text_color=COLORS["muted"],
                anchor="w",
            ).pack(anchor="w")
            if item.quantity > item.stock:
                ctk.CTkLabel(
                    info,
                    text=f"На складе только {item.stock} шт.",
                    text_color=COLORS["danger"],
                    anchor="w",
                ).pack(anchor="w")
            controls = ctk.CTkFrame(row, fg_color="transparent")
            controls.pack(side="right", padx=10)
            ctk.CTkButton(
                controls,
                text="−",
                width=32,
                command=lambda pid=item.product_id, qty=item.quantity: self._change_qty(pid, qty - 1),
            ).pack(side="left", padx=2)
            ctk.CTkLabel(controls, text=str(item.quantity), width=24).pack(side="left")
            ctk.CTkButton(
                controls,
                text="+",
                width=32,
                state="disabled" if item.quantity >= min(item.stock, 99) else "normal",
                command=lambda pid=item.product_id, qty=item.quantity: self._change_qty(pid, qty + 1),
            ).pack(side="left", padx=2)
            ctk.CTkButton(
                controls,
                text="Удалить",
                width=80,
                fg_color=COLORS["line"],
                text_color=COLORS["text"],
                hover_color="#D5DBE1",
                command=lambda pid=item.product_id: self._change_qty(pid, 0),
            ).pack(side="left", padx=(8, 0))
        cost = self.cart_service.calculate(self.user.id)
        ctk.CTkLabel(
            right,
            text="Расчёт стоимости",
            font=ctk.CTkFont(size=18, weight="bold"),
            anchor="w",
        ).pack(anchor="w", padx=16, pady=(16, 8))
        for label, value in (
            ("Сумма товаров", format_money(cost.subtotal)),
            ("Скидка", format_money(cost.discount)),
            ("Доставка", format_money(cost.delivery)),
        ):
            line = ctk.CTkFrame(right, fg_color="transparent")
            line.pack(fill="x", padx=16, pady=2)
            ctk.CTkLabel(line, text=label, text_color=COLORS["muted"]).pack(side="left")
            ctk.CTkLabel(line, text=value).pack(side="right")
        total_line = ctk.CTkFrame(right, fg_color="transparent")
        total_line.pack(fill="x", padx=16, pady=(8, 4))
        ctk.CTkLabel(total_line, text="Итого", font=ctk.CTkFont(size=16, weight="bold")).pack(side="left")
        ctk.CTkLabel(
            total_line,
            text=format_money(cost.total),
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=COLORS["accent"],
        ).pack(side="right")
        ctk.CTkLabel(
            right,
            text=pricing_rules(),
            justify="left",
            anchor="w",
            wraplength=300,
            text_color=COLORS["muted"],
        ).pack(fill="x", padx=16, pady=8)
        self.address_entry = ctk.CTkEntry(right, placeholder_text="Адрес доставки")
        self.address_entry.insert(0, address)
        self.address_entry.pack(fill="x", padx=16, pady=4)
        self.comment_entry = ctk.CTkEntry(right, placeholder_text="Комментарий к заказу")
        self.comment_entry.insert(0, comment)
        self.comment_entry.pack(fill="x", padx=16, pady=4)
        accent_button(
            right,
            "Оформить заказ",
            self._checkout,
            state="disabled" if not items else "normal",
        ).pack(fill="x", padx=16, pady=12)

    def _change_qty(self, product_id: int, new_quantity: int) -> None:
        address = self.address_entry.get()
        comment = self.comment_entry.get()
        if new_quantity <= 0:
            ok, _ = self._guard(lambda: self.cart_service.remove_item(self.user.id, product_id))
        else:
            ok, _ = self._guard(
                lambda: self.cart_service.update_quantity(
                    self.user.id, product_id, new_quantity
                )
            )
        if ok:
            self.build_cart(address, comment)

    def _checkout(self) -> None:
        ok, order = self._guard(
            lambda: self.order_service.checkout(
                self.user.id,
                self.address_entry.get(),
                self.comment_entry.get(),
            )
        )
        if ok and order is not None:
            messagebox.showinfo(
                "Заказ оформлен",
                f"Заказ №{order.id} на сумму {format_money(order.total)} создан.",
                parent=self,
            )
            self.navigate("orders")

    def build_orders(self) -> None:
        self._clear_content()
        subtitle = "Все заказы магазина" if self.user.is_admin else "Только ваши заказы"
        self._header("Заказы", subtitle)
        self.orders_list = ctk.CTkScrollableFrame(self.content, fg_color="transparent")
        filters = ctk.CTkFrame(self.content, fg_color="transparent")
        filters.pack(fill="x", padx=18, pady=4)
        self.order_search = ctk.CTkEntry(filters, placeholder_text="Номер, клиент или адрес")
        self.order_search.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.order_search.bind("<KeyRelease>", lambda _e: self._render_orders())
        self.order_status = ctk.CTkComboBox(
            filters,
            values=["Все статусы", *STATUS_TITLES.values()],
            width=180,
            command=lambda _v: self._render_orders(),
        )
        self.order_status.pack(side="left", padx=(0, 8))
        self.order_sort = ctk.CTkComboBox(
            filters,
            values=list(ORDER_SORTS.values()),
            width=190,
            command=lambda _v: self._render_orders(),
        )
        self.order_sort.pack(side="left")
        self.orders_list.pack(fill="both", expand=True, padx=12, pady=8)
        self._render_orders()

    def _render_orders(self) -> None:
        if self.orders_list is None or not self.orders_list.winfo_exists():
            return
        for child in self.orders_list.winfo_children():
            child.destroy()
        status_title = self.order_status.get()
        status = None
        if status_title and status_title != "Все статусы":
            status = {label: key for key, label in STATUS_TITLES.items()}.get(status_title)
        sort_key = {label: key for key, label in ORDER_SORTS.items()}.get(
            self.order_sort.get(),
            "new",
        )
        user_id = None if self.user.is_admin else self.user.id
        ok, orders = self._guard(
            lambda: self.order_service.list_orders(
                user_id=user_id,
                status=status,
                search=self.order_search.get(),
                sort=sort_key,
            )
        )
        if not ok or not orders:
            ctk.CTkLabel(self.orders_list, text="Заказов нет", text_color=COLORS["muted"]).pack(pady=20)
            return
        for order in orders:
            self._order_row(order)

    def _order_row(self, order: Order) -> None:
        row = ctk.CTkFrame(self.orders_list, fg_color=COLORS["card"], corner_radius=14)
        row.pack(fill="x", padx=8, pady=6)
        ctk.CTkLabel(
            row,
            text=f"№{order.id}",
            font=ctk.CTkFont(size=16, weight="bold"),
            width=70,
        ).pack(side="left", padx=(12, 4), pady=12)
        info = ctk.CTkFrame(row, fg_color="transparent")
        info.pack(side="left", fill="x", expand=True, pady=8)
        who = order.customer_name if self.user.is_admin else order.delivery_address
        ctk.CTkLabel(info, text=who, anchor="w").pack(anchor="w")
        ctk.CTkLabel(
            info,
            text=format_datetime(order.created_at),
            text_color=COLORS["muted"],
            anchor="w",
        ).pack(anchor="w")
        ctk.CTkLabel(
            row,
            text=STATUS_TITLES.get(order.status, order.status),
            text_color="white",
            fg_color=STATUS_COLORS.get(order.status, "#4A5568"),
            corner_radius=8,
            width=120,
            height=28,
        ).pack(side="left", padx=8)
        ctk.CTkLabel(
            row,
            text=format_money(order.total),
            font=ctk.CTkFont(size=15, weight="bold"),
            width=130,
        ).pack(side="left", padx=6)
        accent_button(
            row,
            "Открыть",
            lambda oid=order.id: OrderDialog(self, oid),
            width=110,
            height=32,
        ).pack(side="right", padx=12)

    def build_products(self) -> None:
        self._clear_content()
        self._header("Товары", "Добавление, изменение, скрытие и удаление")
        self.products_list = ctk.CTkScrollableFrame(self.content, fg_color="transparent")
        bar = ctk.CTkFrame(self.content, fg_color="transparent")
        bar.pack(fill="x", padx=18, pady=4)
        self.product_search = ctk.CTkEntry(bar, placeholder_text="Поиск товара")
        self.product_search.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.product_search.bind("<KeyRelease>", lambda _e: self._render_products())
        accent_button(bar, "Добавить товар", lambda: ProductDialog(self, None), width=170).pack(
            side="left"
        )
        self.products_list.pack(fill="both", expand=True, padx=12, pady=8)
        self._render_products()

    def _render_products(self) -> None:
        if self.products_list is None or not self.products_list.winfo_exists():
            return
        for child in self.products_list.winfo_children():
            child.destroy()
        ok, products = self._guard(
            lambda: self.catalog.list_products(
                search=self.product_search.get(),
                include_hidden=True,
                sort="name_asc",
            )
        )
        if not ok or not products:
            ctk.CTkLabel(self.products_list, text="Товаров нет", text_color=COLORS["muted"]).pack(pady=20)
            return
        for product in products:
            row = ctk.CTkFrame(self.products_list, fg_color=COLORS["card"], corner_radius=14)
            row.pack(fill="x", padx=8, pady=5)
            ctk.CTkLabel(
                row, text="", image=self.images.get(product.image_path, (64, 64))
            ).pack(side="left", padx=10, pady=8)
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(info, text=product.name, anchor="w").pack(anchor="w")
            state = "в каталоге" if product.is_active else "скрыт"
            ctk.CTkLabel(
                info,
                text=f"{product.category_name}  ·  {format_money(product.price)}  ·  {product.stock} шт.  ·  {state}",
                text_color=COLORS["muted"],
                anchor="w",
            ).pack(anchor="w")
            ctk.CTkButton(
                row,
                text="Изменить",
                width=100,
                fg_color=COLORS["line"],
                text_color=COLORS["text"],
                hover_color="#D5DBE1",
                command=lambda item=product: ProductDialog(self, item),
            ).pack(side="left", padx=4)
            ctk.CTkButton(
                row,
                text="Вернуть" if not product.is_active else "Скрыть",
                width=100,
                fg_color=COLORS["line"],
                text_color=COLORS["text"],
                hover_color="#D5DBE1",
                command=lambda pid=product.id, active=product.is_active: self._toggle_product(pid, not active),
            ).pack(side="left", padx=4)
            ctk.CTkButton(
                row,
                text="Удалить",
                width=100,
                fg_color="#F8D7D3",
                text_color=COLORS["danger"],
                hover_color="#F0C2BC",
                command=lambda pid=product.id, title=product.name: self._delete_product(pid, title),
            ).pack(side="left", padx=(4, 12))

    def _toggle_product(self, product_id: int, active: bool) -> None:
        ok, _ = self._guard(lambda: self.catalog.set_active(product_id, active))
        if ok:
            self._render_products()

    def _delete_product(self, product_id: int, title: str) -> None:
        if not messagebox.askyesno("Удаление", f"Удалить товар «{title}»?", parent=self):
            return
        ok, message = self._guard(lambda: self.catalog.delete_product(product_id))
        if ok:
            messagebox.showinfo("Товары", message, parent=self)
            self._render_products()

    def build_users(self) -> None:
        self._clear_content()
        self._header("Пользователи", "Поиск, изменение профиля и удаление без заказов")
        self.users_list = ctk.CTkScrollableFrame(self.content, fg_color="transparent")
        bar = ctk.CTkFrame(self.content, fg_color="transparent")
        bar.pack(fill="x", padx=18, pady=4)
        self.user_search = ctk.CTkEntry(bar, placeholder_text="Имя, email или телефон")
        self.user_search.pack(side="left", fill="x", expand=True)
        self.user_search.bind("<KeyRelease>", lambda _e: self._render_users())
        self.users_list.pack(fill="both", expand=True, padx=12, pady=8)
        self._render_users()

    def _render_users(self) -> None:
        if self.users_list is None or not self.users_list.winfo_exists():
            return
        for child in self.users_list.winfo_children():
            child.destroy()
        ok, users = self._guard(lambda: self.auth.list_users(self.user_search.get()))
        if not ok or not users:
            ctk.CTkLabel(self.users_list, text="Никого не найдено", text_color=COLORS["muted"]).pack(pady=20)
            return
        for user in users:
            row = ctk.CTkFrame(self.users_list, fg_color=COLORS["card"], corner_radius=14)
            row.pack(fill="x", padx=8, pady=5)
            ctk.CTkLabel(row, text="", image=self.images.get(user.avatar_path, (48, 48))).pack(
                side="left", padx=10, pady=8
            )
            info = ctk.CTkFrame(row, fg_color="transparent")
            info.pack(side="left", fill="x", expand=True)
            role = "Администратор" if user.is_admin else "Покупатель"
            ctk.CTkLabel(info, text=user.full_name, anchor="w").pack(anchor="w")
            ctk.CTkLabel(
                info,
                text=f"{role}  ·  {user.email}  ·  {user.phone}",
                text_color=COLORS["muted"],
                anchor="w",
            ).pack(anchor="w")
            ctk.CTkButton(
                row,
                text="Изменить",
                width=110,
                fg_color=COLORS["line"],
                text_color=COLORS["text"],
                hover_color="#D5DBE1",
                command=lambda item=user: UserDialog(self, item),
            ).pack(side="left", padx=4)
            ctk.CTkButton(
                row,
                text="Удалить",
                width=110,
                fg_color="#F8D7D3",
                text_color=COLORS["danger"],
                hover_color="#F0C2BC",
                command=lambda uid=user.id, title=user.full_name: self._delete_user(uid, title),
            ).pack(side="left", padx=(4, 12))

    def _delete_user(self, user_id: int, title: str) -> None:
        if not messagebox.askyesno("Удаление", f"Удалить пользователя «{title}»?", parent=self):
            return
        ok, _ = self._guard(lambda: self.auth.delete_user(user_id, self.user.id))
        if ok:
            self._render_users()


class ProductDialog(ctk.CTkToplevel):
    """Форма добавления и редактирования товара."""

    def __init__(self, app: ShopApp, product: Product | None) -> None:
        super().__init__(app)
        self.app = app
        self.product = product
        self.image_path = product.image_path if product else "assets/placeholder.png"
        self.title("Новый товар" if product is None else "Редактирование товара")
        self.geometry("520x700")
        self.resizable(False, False)
        self.transient(app)
        self.grab_set()
        self.configure(fg_color=COLORS["bg"])
        self.bind("<Escape>", lambda _e: self.destroy())
        body = ctk.CTkScrollableFrame(self, fg_color=COLORS["card"])
        body.pack(fill="both", expand=True, padx=12, pady=12)
        self.preview = ctk.CTkLabel(body, text="")
        self.preview.pack(pady=(8, 4))
        self._show_preview()
        ctk.CTkButton(body, text="Выбрать изображение", command=self._choose_image).pack(pady=4)
        self.name_entry = ctk.CTkEntry(body, placeholder_text="Название")
        self.name_entry.pack(fill="x", padx=12, pady=4)
        self.category_box = ctk.CTkComboBox(body, values=["—"])
        self.category_box.pack(fill="x", padx=12, pady=4)
        new_row = ctk.CTkFrame(body, fg_color="transparent")
        new_row.pack(fill="x", padx=12, pady=4)
        self.new_category = ctk.CTkEntry(new_row, placeholder_text="Новая категория")
        self.new_category.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(new_row, text="Добавить", width=110, command=self._add_category).pack(side="left")
        money_row = ctk.CTkFrame(body, fg_color="transparent")
        money_row.pack(fill="x", padx=12, pady=4)
        self.price_entry = ctk.CTkEntry(money_row, placeholder_text="Цена")
        self.price_entry.pack(side="left", fill="x", expand=True, padx=(0, 6))
        self.stock_entry = ctk.CTkEntry(money_row, placeholder_text="Остаток")
        self.stock_entry.pack(side="left", fill="x", expand=True)
        self.description = ctk.CTkTextbox(body, height=110)
        self.description.pack(fill="x", padx=12, pady=4)
        self.active = ctk.CTkCheckBox(body, text="Показывать в каталоге")
        self.active.pack(anchor="w", padx=12, pady=4)
        self.active.select()
        accent_button(body, "Сохранить", self._save).pack(fill="x", padx=12, pady=(8, 12))
        self._reload_categories(product.category_name if product else None)
        if product is not None:
            self.name_entry.insert(0, product.name)
            self.price_entry.insert(0, f"{product.price:.2f}")
            self.stock_entry.insert(0, str(product.stock))
            self.description.insert("1.0", product.description)
            if not product.is_active:
                self.active.deselect()

    def _show_preview(self) -> None:
        self.preview.configure(image=self.app.images.get(self.image_path, (220, 140)))

    def _reload_categories(self, select: str | None) -> None:
        categories = self.app.catalog.list_categories()
        values = [item.name for item in categories] or ["—"]
        self.category_box.configure(values=values)
        if select and select in values:
            self.category_box.set(select)
        else:
            self.category_box.set(values[0])

    def _add_category(self) -> None:
        ok, category = self.app._guard(
            lambda: self.app.catalog.add_category(self.new_category.get()),
            parent=self,
        )
        if ok and category is not None:
            self.new_category.delete(0, "end")
            self._reload_categories(category.name)

    def _choose_image(self) -> None:
        source = filedialog.askopenfilename(
            parent=self,
            title="Изображение товара",
            filetypes=[("Изображения", "*.png *.jpg *.jpeg *.webp")],
        )
        if not source:
            return
        suffix = Path(source).suffix.lower()
        if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
            messagebox.showwarning("Изображение", "Нужен файл PNG, JPG или WEBP", parent=self)
            return
        folder = ASSETS_DIR / "products" / "uploads"
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / f"{uuid.uuid4().hex}{suffix}"
        shutil.copy2(source, dest)
        self.image_path = dest.relative_to(ROOT).as_posix()
        self._show_preview()

    def _save(self) -> None:
        names = {item.name: item.id for item in self.app.catalog.list_categories()}
        category_id = names.get(self.category_box.get())
        if category_id is None:
            messagebox.showwarning("Проверьте данные", "Выберите категорию", parent=self)
            return
        name = self.name_entry.get()
        description = self.description.get("1.0", "end-1c")
        price = self.price_entry.get()
        stock = self.stock_entry.get()
        active = bool(self.active.get())

        def action():
            if self.product is None:
                return self.app.catalog.add_product(
                    category_id,
                    name,
                    description,
                    price,
                    stock,
                    self.image_path,
                    active,
                )
            return self.app.catalog.update_product(
                self.product.id,
                category_id,
                name,
                description,
                price,
                stock,
                self.image_path,
                active,
            )

        ok, _ = self.app._guard(action, parent=self)
        if ok:
            self.destroy()
            self.app.navigate("products")


class OrderDialog(ctk.CTkToplevel):
    """Карточка заказа: состав, суммы и статус."""

    def __init__(self, app: ShopApp, order_id: int) -> None:
        super().__init__(app)
        self.app = app
        self.order_id = order_id
        self.title(f"Заказ №{order_id}")
        self.geometry("560x680")
        self.resizable(False, False)
        self.transient(app)
        self.grab_set()
        self.configure(fg_color=COLORS["bg"])
        self.bind("<Escape>", lambda _e: self.destroy())
        ok, order = app._guard(lambda: app.order_service.get_order(order_id), parent=self)
        if not ok or order is None:
            self.destroy()
            return
        body = ctk.CTkScrollableFrame(self, fg_color=COLORS["card"])
        body.pack(fill="both", expand=True, padx=12, pady=12)
        ctk.CTkLabel(
            body,
            text=f"Заказ №{order.id}",
            font=ctk.CTkFont(size=22, weight="bold"),
        ).pack(anchor="w", padx=12, pady=(8, 0))
        ctk.CTkLabel(
            body,
            text=f"{order.customer_name}\n{format_datetime(order.created_at)}\n{order.delivery_address}",
            justify="left",
            anchor="w",
        ).pack(anchor="w", padx=12, pady=4)
        if order.comment:
            ctk.CTkLabel(body, text=f"Комментарий: {order.comment}", anchor="w", wraplength=480).pack(
                anchor="w", padx=12
            )
        for item in order.items:
            ctk.CTkLabel(
                body,
                text=(
                    f"{item.product_name}: {item.quantity} × {format_money(item.unit_price)} "
                    f"= {format_money(item.line_total)}"
                ),
                anchor="w",
                wraplength=480,
            ).pack(anchor="w", padx=12, pady=2)
        ctk.CTkLabel(
            body,
            text=(
                f"Сумма {format_money(order.subtotal)}\n"
                f"Скидка {format_money(order.discount)}\n"
                f"Доставка {format_money(order.delivery_cost)}\n"
                f"Итого {format_money(order.total)}"
            ),
            justify="left",
            anchor="w",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(anchor="w", padx=12, pady=8)
        if app.user.is_admin:
            self.status_box = ctk.CTkComboBox(body, values=list(STATUS_TITLES.values()))
            self.status_box.set(STATUS_TITLES.get(order.status, order.status))
            self.status_box.pack(fill="x", padx=12, pady=6)
            accent_button(body, "Сохранить статус", self._save_status).pack(fill="x", padx=12, pady=8)
        elif order.status in {"new", "assembling"}:
            accent_button(body, "Отменить заказ", self._cancel).pack(fill="x", padx=12, pady=8)

    def _save_status(self) -> None:
        code = {label: key for key, label in STATUS_TITLES.items()}[self.status_box.get()]
        if code == "cancelled" and not messagebox.askyesno(
            "Отмена",
            "Отменить заказ и вернуть товары на склад?",
            parent=self,
        ):
            return
        ok, _ = self.app._guard(
            lambda: self.app.order_service.set_status(self.order_id, code, self.app.user),
            parent=self,
        )
        if ok:
            self.destroy()
            self.app.navigate("orders")

    def _cancel(self) -> None:
        if not messagebox.askyesno(
            "Отмена",
            "Отменить заказ и вернуть товары на склад?",
            parent=self,
        ):
            return
        ok, _ = self.app._guard(
            lambda: self.app.order_service.cancel(self.order_id, self.app.user),
            parent=self,
        )
        if ok:
            self.destroy()
            self.app.navigate("orders")


class UserDialog(ctk.CTkToplevel):
    """Изменение ФИО и телефона пользователя."""

    def __init__(self, app: ShopApp, user: User) -> None:
        super().__init__(app)
        self.app = app
        self.user_id = user.id
        self.title("Профиль пользователя")
        self.geometry("460x280")
        self.resizable(False, False)
        self.transient(app)
        self.grab_set()
        self.configure(fg_color=COLORS["card"])
        self.bind("<Escape>", lambda _e: self.destroy())
        ctk.CTkLabel(self, text=user.email, text_color=COLORS["muted"]).pack(pady=(18, 6))
        self.name_entry = ctk.CTkEntry(self, width=380)
        self.name_entry.insert(0, user.full_name)
        self.name_entry.pack(pady=4)
        self.phone_entry = ctk.CTkEntry(self, width=380)
        self.phone_entry.insert(0, user.phone)
        self.phone_entry.pack(pady=4)
        accent_button(self, "Сохранить", self._save, width=200).pack(pady=16)

    def _save(self) -> None:
        ok, updated = self.app._guard(
            lambda: self.app.auth.update_profile(
                self.user_id,
                self.name_entry.get(),
                self.phone_entry.get(),
            ),
            parent=self,
        )
        if not ok or updated is None:
            return
        section = self.app.section
        if updated.id == self.app.user.id:
            self.app.user = updated
            self.app.show_shell(section)
            return
        self.destroy()
        self.app.navigate("users")


def run() -> None:
    ctk.set_appearance_mode("light")
    ctk.set_default_color_theme("blue")
    app = ShopApp()
    app.mainloop()