import logging
import re

from flask import Blueprint, request, jsonify
from flask_jwt_extended import jwt_required, get_jwt_identity

from services.auth_service import AuthService

logger = logging.getLogger(__name__)
auth_bp = Blueprint("auth", __name__)
_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


@auth_bp.route("/register", methods=["POST"])
def register():
    """Register a new user with bounded, validated input."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "message": "A JSON body is required."}), 400

    name = data.get("name")
    email = data.get("email")
    password = data.get("password")
    if not all(isinstance(value, str) for value in (name, email, password)):
        return jsonify({"success": False, "message": "Name, email, and password are required."}), 400

    name = name.strip()
    email = email.strip().lower()
    if not 2 <= len(name) <= 100:
        return jsonify({"success": False, "message": "Name must be between 2 and 100 characters."}), 400
    if len(email) > 120 or not _EMAIL_RE.fullmatch(email):
        return jsonify({"success": False, "message": "A valid email address is required."}), 400
    if not 12 <= len(password) <= 128:
        return jsonify({"success": False, "message": "Password must be between 12 and 128 characters."}), 400

    try:
        result = AuthService.register_user(name=name, email=email, password=password)
        return jsonify(result), 201 if result.get("success") else 400
    except Exception:
        logger.exception("Registration endpoint failed")
        return jsonify({"success": False, "message": "Registration failed"}), 500


@auth_bp.route("/login", methods=["POST"])
def login():
    """Authenticate user and return tokens."""
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "message": "A JSON body is required."}), 400
    email = data.get("email")
    password = data.get("password")
    if not isinstance(email, str) or not isinstance(password, str) or not email.strip() or not password:
        return jsonify({"success": False, "message": "Email and password are required."}), 400
    if len(email) > 120 or len(password) > 128:
        return jsonify({"success": False, "message": "Invalid email or password."}), 401
    try:
        result = AuthService.login_user(email=email.strip().lower(), password=password)
        return jsonify(result), 200 if result.get("success") else 401
    except Exception:
        logger.exception("Login endpoint failed")
        return jsonify({"success": False, "message": "Login failed"}), 500


@auth_bp.route("/refresh", methods=["POST"])
@jwt_required(refresh=True)
def refresh():
    try:
        result = AuthService.refresh_token(get_jwt_identity())
        return jsonify(result), 200 if result.get("success") else 401
    except Exception:
        logger.exception("Refresh endpoint failed")
        return jsonify({"success": False, "message": "Token refresh failed"}), 500


@auth_bp.route("/me", methods=["GET"])
@jwt_required()
def get_current_user():
    user = AuthService.get_user_by_id(get_jwt_identity())
    if not user or not user.is_active:
        return jsonify({"success": False, "message": "User not found"}), 404
    return jsonify({"success": True, "user": user.to_dict()}), 200


@auth_bp.route("/preferences", methods=["PUT"])
@jwt_required()
def update_preferences():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"success": False, "message": "Preferences data is required."}), 400
    result = AuthService.update_user_preferences(get_jwt_identity(), data)
    return jsonify(result), 200 if result.get("success") else 400


@auth_bp.route("/deactivate", methods=["POST"])
@jwt_required()
def deactivate_account():
    result = AuthService.deactivate_user(get_jwt_identity())
    return jsonify(result), 200 if result.get("success") else 400
