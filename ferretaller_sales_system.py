"""
Ferretaller - Sistema de ventas online (simulado)
Versión interactiva con lectura de catálogo y guardado de ventas.

Ejecutar:
- Demo automática:  python ferretaller_sales_system.py --demo
- Cargar catálogo interactivo:  python ferretaller_sales_system.py --catalog catalogo.json
- Guardar ventas:  python ferretaller_sales_system.py --catalog catalogo.json --guardar ventas.json
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import uuid
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Dict, List, Optional
import unittest
from pathlib import Path

# Configuración de logging
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger("ferretaller")

# ---------- Modelos ----------

@dataclass
class Product:
    sku: str
    name: str
    price: float
    stock: int = 0

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


@dataclass
class CartItem:
    sku: str
    quantity: int


@dataclass
class Order:
    order_id: str
    items: List[CartItem]
    total: float
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def to_dict(self) -> Dict[str, object]:
        return asdict(self)


# ---------- Servicios / Lógica ----------

class Inventory:
    """Gestiona los productos en memoria."""

    def __init__(self) -> None:
        self._products: Dict[str, Product] = {}

    def add_product(self, product: Product) -> None:
        if product.sku in self._products:
            raise ValueError(f"Producto con SKU {product.sku} ya existe")
        if product.price < 0 or product.stock < 0:
            raise ValueError("Precio o stock no válidos")
        self._products[product.sku] = product

    def update_stock(self, sku: str, delta: int) -> None:
        product = self._get_product_or_raise(sku)
        new_stock = product.stock + delta
        if new_stock < 0:
            raise ValueError("Stock insuficiente")
        product.stock = new_stock

    def list_products(self) -> List[Product]:
        return list(self._products.values())

    def find(self, sku: str) -> Optional[Product]:
        return self._products.get(sku)

    def _get_product_or_raise(self, sku: str) -> Product:
        product = self.find(sku)
        if product is None:
            raise KeyError(f"Producto con SKU {sku} no encontrado")
        return product


class CheckoutService:
    """Calcula totales y genera órdenes."""

    def __init__(self, inventory: Inventory) -> None:
        self.inventory = inventory
        self._orders: Dict[str, Order] = {}

    def calculate_total(self, items: List[CartItem]) -> float:
        total = 0.0
        for item in items:
            product = self.inventory.find(item.sku)
            if product is None:
                raise KeyError(f"SKU no encontrado: {item.sku}")
            if item.quantity <= 0 or item.quantity > product.stock:
                raise ValueError(f"Cantidad inválida para SKU {item.sku}")
            total += product.price * item.quantity
        return round(total, 2)

    def create_order(self, items: List[CartItem]) -> Order:
        total = self.calculate_total(items)
        for item in items:
            self.inventory.update_stock(item.sku, -item.quantity)
        order_id = str(uuid.uuid4())
        order = Order(order_id=order_id, items=items, total=total)
        self._orders[order_id] = order
        logger.info("Orden creada: %s (total=%s)", order_id, total)
        return order


# ---------- Persistencia ----------

class JsonPersistence:
    """Guarda o carga productos y ventas en formato JSON."""

    def __init__(self, filepath: str) -> None:
        self.filepath = filepath

    def save_catalog(self, inventory: Inventory) -> None:
        data = [p.to_dict() for p in inventory.list_products()]
        with open(self.filepath, "w", encoding="utf-8") as fh:
            json.dump({"products": data}, fh, ensure_ascii=False, indent=2)

    def load_catalog(self, inventory: Inventory) -> None:
        try:
            with open(self.filepath, "r", encoding="utf-8") as fh:
                content = json.load(fh)
        except FileNotFoundError:
            logger.warning("No se encontró el archivo de catálogo: %s", self.filepath)
            return
        for raw in content.get("products", []):
            prod = Product(
                sku=raw["sku"],
                name=raw["name"],
                price=float(raw["price"]),
                stock=int(raw["stock"]),
            )
            try:
                inventory.add_product(prod)
            except ValueError:
                existing = inventory.find(prod.sku)
                if existing:
                    existing.stock = prod.stock

    # NUEVO: guardar ventas
    def append_sale(self, order: Order) -> None:
        """Agrega una orden al archivo JSON de ventas."""
        data = {"ventas": []}
        file = Path(self.filepath)
        if file.exists():
            try:
                with open(file, "r", encoding="utf-8") as fh:
                    data = json.load(fh)
            except json.JSONDecodeError:
                data = {"ventas": []}

        data.setdefault("ventas", []).append(order.to_dict())

        with open(file, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)

        logger.info("Venta guardada en %s", self.filepath)


# ---------- CLI / Modo interactivo ----------

def interactive_purchase(catalog_path: str, save_path: Optional[str] = None) -> None:
    """Permite al usuario comprar productos desde el catálogo JSON."""
    inv = Inventory()
    pers = JsonPersistence(catalog_path)
    pers.load_catalog(inv)
    checkout = CheckoutService(inv)
    sales_persistence = JsonPersistence(save_path) if save_path else None

    print("\n🧰 Bienvenido a Ferretaller Hernández 🧰\n")
    print("Productos disponibles:\n")
    for p in inv.list_products():
        print(f"{p.sku}: {p.name} (Precio: ${p.price}, Stock: {p.stock})")

    items: List[CartItem] = []
    while True:
        sku = input("\nIngrese el SKU (o ENTER para terminar): ").strip()
        if not sku:
            break
        prod = inv.find(sku)
        if not prod:
            print("❌ SKU no encontrado.")
            continue
        try:
            qty = int(input(f"Ingrese cantidad para {prod.name}: "))
        except ValueError:
            print("⚠️ Ingrese un número válido.")
            continue
        if qty <= 0 or qty > prod.stock:
            print("⚠️ Cantidad inválida o sin stock suficiente.")
            continue
        items.append(CartItem(sku=sku, quantity=qty))

    if not items:
        print("\nNo se agregaron productos. Saliendo.")
        return

    order = checkout.create_order(items)
    print("\n✅ Orden creada exitosamente:\n")
    print(json.dumps(order.to_dict(), indent=2, ensure_ascii=False))

    # Guardar venta si se indicó
    if sales_persistence:
        sales_persistence.append_sale(order)
        print(f"\n🗂 Venta guardada en {save_path}\n")

    print("Gracias por su compra 🧱🔩\n")


# ---------- Demo rápida ----------

def demo_run() -> int:
    inv = Inventory()
    inv.add_product(Product("TAL-001", "Taladro 500W", 1299.99, 10))
    inv.add_product(Product("CLV-002", "Clavo x1000", 49.5, 200))
    checkout = CheckoutService(inv)
    order = checkout.create_order([CartItem("TAL-001", 1), CartItem("CLV-002", 2)])
    print(json.dumps(order.to_dict(), indent=2, ensure_ascii=False))
    return 0


# ---------- Tests ----------

class TestFerretaller(unittest.TestCase):
    def setUp(self) -> None:
        self.inv = Inventory()
        self.inv.add_product(Product("P1", "Prod1", 10.0, 5))
        self.inv.add_product(Product("P2", "Prod2", 2.5, 100))
        self.checkout = CheckoutService(self.inv)

    def test_total(self) -> None:
        total = self.checkout.calculate_total([CartItem("P1", 2), CartItem("P2", 4)])
        self.assertAlmostEqual(total, 2 * 10.0 + 4 * 2.5)


# ---------- Main ----------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ferretaller - Sistema de ventas simulado")
    parser.add_argument("--demo", action="store_true", help="Ejecuta demo automática")
    parser.add_argument("--catalog", type=str, help="Ruta al catálogo JSON")
    parser.add_argument("--guardar", type=str, help="Ruta al archivo donde guardar ventas (opcional)")
    args = parser.parse_args()

    if args.demo:
        sys.exit(demo_run())

    if args.catalog:
        interactive_purchase(args.catalog, args.guardar)
    else:
        unittest.main()
