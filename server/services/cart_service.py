import logging
import uuid
from datetime import datetime

from app import db
from models import Cart, Product

logger = logging.getLogger(__name__)
MAX_CART_QUANTITY = 100


class CartService:
    """Cart operations always return structured dictionaries."""

    @staticmethod
    def _valid_quantity(quantity, allow_zero=False):
        minimum = 0 if allow_zero else 1
        return (
            isinstance(quantity, int)
            and not isinstance(quantity, bool)
            and minimum <= quantity <= MAX_CART_QUANTITY
        )

    def add_to_cart(self, user_id: str, product_id: str, quantity: int = 1):
        if not self._valid_quantity(quantity):
            return {"success": False, "message": "Quantity must be an integer from 1 to 100."}
        if not isinstance(product_id, str) or not product_id.strip():
            return {"success": False, "message": "A valid product_id is required."}
        try:
            product = Product.query.filter_by(id=product_id, is_active=True).first()
            if not product:
                return {"success": False, "message": "Product not found."}
            cart_item = Cart.query.filter_by(user_id=user_id, product_id=product_id).first()
            new_quantity = quantity + (cart_item.quantity if cart_item else 0)
            if not product.stock or new_quantity > product.stock:
                return {"success": False, "message": "Requested quantity exceeds available stock."}
            if cart_item:
                cart_item.quantity = new_quantity
                cart_item.updated_at = datetime.utcnow()
            else:
                cart_item = Cart(
                    id=str(uuid.uuid4()),
                    user_id=user_id,
                    product_id=product_id,
                    quantity=quantity,
                )
                db.session.add(cart_item)
            db.session.commit()
            return {
                "success": True,
                "message": "Product added to cart.",
                "cart_item": cart_item.to_dict(),
                "product": product.to_dict(),
            }
        except Exception:
            db.session.rollback()
            logger.exception("Failed to add item to cart")
            return {"success": False, "message": "Could not add product to cart."}

    def get_cart(self, user_id: str):
        try:
            cart_items = Cart.query.filter_by(user_id=user_id).all()
            cart_data = []
            for item in cart_items:
                product = Product.query.filter_by(id=item.product_id, is_active=True).first()
                if product:
                    cart_data.append({**item.to_dict(), "product": product.to_dict()})
            return cart_data
        except Exception:
            logger.exception("Failed to retrieve cart")
            return []

    def remove_from_cart(self, user_id: str, item_id: str):
        try:
            cart_item = Cart.query.filter_by(id=item_id, user_id=user_id).first()
            if not cart_item:
                return {"success": False, "message": "Item not found in cart."}
            db.session.delete(cart_item)
            db.session.commit()
            return {"success": True, "message": "Item removed from cart."}
        except Exception:
            db.session.rollback()
            logger.exception("Failed to remove cart item")
            return {"success": False, "message": "Could not remove cart item."}

    def update_cart_quantity(self, user_id: str, item_id: str, quantity: int):
        if not self._valid_quantity(quantity, allow_zero=True):
            return {"success": False, "message": "Quantity must be an integer from 0 to 100."}
        if quantity == 0:
            return self.remove_from_cart(user_id, item_id)
        try:
            cart_item = Cart.query.filter_by(id=item_id, user_id=user_id).first()
            if not cart_item:
                return {"success": False, "message": "Item not found in cart."}
            product = Product.query.filter_by(id=cart_item.product_id, is_active=True).first()
            if not product:
                return {"success": False, "message": "Product is unavailable."}
            if not product.stock or quantity > product.stock:
                return {"success": False, "message": "Requested quantity exceeds available stock."}
            cart_item.quantity = quantity
            cart_item.updated_at = db.func.now()
            db.session.commit()
            return {
                "success": True,
                "message": "Cart updated.",
                "cart_item": cart_item.to_dict(),
                "product": product.to_dict(),
            }
        except Exception:
            db.session.rollback()
            logger.exception("Failed to update cart quantity")
            return {"success": False, "message": "Could not update cart."}

    def clear_cart(self, user_id: str):
        try:
            Cart.query.filter_by(user_id=user_id).delete()
            db.session.commit()
            return {"success": True, "message": "Cart cleared."}
        except Exception:
            db.session.rollback()
            logger.exception("Failed to clear cart")
            return {"success": False, "message": "Could not clear cart."}

    def get_cart_total(self, user_id: str):
        try:
            cart_items = Cart.query.filter_by(user_id=user_id).all()
            total = 0.0
            item_count = 0
            for item in cart_items:
                product = Product.query.filter_by(id=item.product_id, is_active=True).first()
                if product:
                    total += float(product.price) * item.quantity
                    item_count += item.quantity
            return {
                "success": True,
                "total": round(total, 2),
                "item_count": item_count,
                "formatted_total": f"${total:.2f}",
            }
        except Exception:
            logger.exception("Failed to calculate cart total")
            return {"success": False, "message": "Could not calculate cart total."}
