from flask import Blueprint, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from services.cart_service import CartService

cart_bp = Blueprint("cart", __name__)
cart_service = CartService()


def _payload():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else None


@cart_bp.route("/cart/<user_id>", methods=["GET"])
@jwt_required()
def get_cart(user_id):
    current_user = get_jwt_identity()
    if current_user != user_id:
        return jsonify({"success": False, "message": "Unauthorized"}), 403
    return jsonify({"success": True, "items": cart_service.get_cart(current_user)}), 200


@cart_bp.route("/cart/add", methods=["POST"])
@jwt_required()
def add_to_cart():
    data = _payload()
    if not data:
        return jsonify({"success": False, "message": "A JSON body is required."}), 400
    product_id = data.get("product_id")
    quantity = data.get("quantity", 1)
    if not isinstance(product_id, str) or not product_id.strip():
        return jsonify({"success": False, "message": "product_id is required."}), 400
    if not isinstance(quantity, int) or isinstance(quantity, bool) or not 1 <= quantity <= 100:
        return jsonify({"success": False, "message": "quantity must be an integer from 1 to 100."}), 400
    result = cart_service.add_to_cart(get_jwt_identity(), product_id, quantity)
    return jsonify(result), 200 if result.get("success") else 400


@cart_bp.route("/cart/remove", methods=["DELETE"])
@jwt_required()
def remove_from_cart():
    data = _payload()
    item_id = data.get("item_id") if data else None
    if not isinstance(item_id, str) or not item_id:
        return jsonify({"success": False, "message": "item_id is required."}), 400
    result = cart_service.remove_from_cart(get_jwt_identity(), item_id)
    status = 200 if result.get("success") else 404 if "not found" in result.get("message", "").lower() else 400
    return jsonify(result), status


@cart_bp.route("/cart/update", methods=["PUT"])
@jwt_required()
def update_cart_quantity():
    data = _payload()
    if not data:
        return jsonify({"success": False, "message": "A JSON body is required."}), 400
    item_id = data.get("item_id")
    quantity = data.get("quantity")
    if not isinstance(item_id, str) or not item_id:
        return jsonify({"success": False, "message": "item_id is required."}), 400
    if not isinstance(quantity, int) or isinstance(quantity, bool) or not 0 <= quantity <= 100:
        return jsonify({"success": False, "message": "quantity must be an integer from 0 to 100."}), 400
    result = cart_service.update_cart_quantity(get_jwt_identity(), item_id, quantity)
    status = 200 if result.get("success") else 404 if "not found" in result.get("message", "").lower() else 400
    return jsonify(result), status


@cart_bp.route("/cart/clear", methods=["DELETE"])
@jwt_required()
def clear_cart():
    result = cart_service.clear_cart(get_jwt_identity())
    return jsonify(result), 200 if result.get("success") else 500
