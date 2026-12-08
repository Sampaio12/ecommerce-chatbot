import logging
import re
import uuid

from flask import Blueprint, request, jsonify, current_app
from flask_jwt_extended import jwt_required, get_jwt_identity, verify_jwt_in_request

from services.chat_service import ChatService
from models.chat_session import ChatSession

logger = logging.getLogger(__name__)
chat_bp = Blueprint("chat", __name__)
chat_service = ChatService()


def _optional_user_id():
    try:
        verify_jwt_in_request(optional=True)
        return get_jwt_identity()
    except Exception as exc:
        # An invalid/expired supplied token must never silently become a guest request.
        if request.headers.get("Authorization"):
            raise PermissionError("Invalid or expired authorization token.") from exc
        return None


def _valid_session_id(value):
    if not isinstance(value, str):
        return None
    try:
        return str(uuid.UUID(value))
    except (ValueError, TypeError, AttributeError):
        # Accept legacy IDs issued by the previous frontend while rejecting
        # path separators and arbitrary-length attacker-controlled identifiers.
        if re.fullmatch(r"[a-z0-9]{16,64}", value):
            return value
        return None


def _owned_session(session_id, user_id):
    session = ChatSession.query.get(session_id)
    if not session:
        return None, (jsonify({"success": False, "message": "Chat session not found"}), 404)
    if session.user_id != user_id:
        return None, (jsonify({"success": False, "message": "Access denied"}), 403)
    return session, None


@chat_bp.route("/message", methods=["POST"])
def send_message():
    try:
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return jsonify({"success": False, "message": "A JSON body is required."}), 400
        user_message = data.get("message")
        if not isinstance(user_message, str) or not user_message.strip():
            return jsonify({"success": False, "message": "Message content is required."}), 400
        max_length = int(current_app.config.get("MAX_CHAT_MESSAGE_LENGTH", 4000))
        if len(user_message) > max_length:
            return jsonify({"success": False, "message": "Message is too long."}), 413

        session_id = _valid_session_id(data.get("session_id")) or (
            str(uuid.uuid4()) if not data.get("session_id") else None
        )
        if not session_id:
            return jsonify({"success": False, "message": "Invalid session_id."}), 400

        user_id = _optional_user_id()
        existing = ChatSession.query.get(session_id)
        if existing and existing.user_id != user_id:
            return jsonify({"success": False, "message": "Access denied"}), 403

        response = chat_service.process_message(session_id, user_message.strip(), user_id)
        return jsonify({"success": True, "response": response, "session_id": session_id}), 200
    except PermissionError as exc:
        return jsonify({"success": False, "message": str(exc)}), 401
    except Exception:
        logger.exception("Error processing chat message")
        return jsonify({"success": False, "message": "Failed to process message"}), 500


@chat_bp.route("/history/<session_id>", methods=["GET"])
def get_chat_history(session_id):
    try:
        session_id = _valid_session_id(session_id)
        if not session_id:
            return jsonify({"success": False, "message": "Invalid session_id."}), 400
        user_id = _optional_user_id()
        chat_session, error = _owned_session(session_id, user_id)
        if error:
            return error

        limit = request.args.get("limit", 50, type=int) or 50
        limit = max(1, min(limit, 100))
        history = chat_service.get_chat_history(session_id, limit)
        return jsonify({"success": True, "history": history, "session": chat_session.to_dict()}), 200
    except PermissionError as exc:
        return jsonify({"success": False, "message": str(exc)}), 401
    except Exception:
        logger.exception("Error retrieving chat history")
        return jsonify({"success": False, "message": "Failed to get chat history"}), 500


@chat_bp.route("/sessions", methods=["GET"])
@jwt_required()
def get_user_sessions():
    try:
        current_user_id = get_jwt_identity()
        sessions = (
            ChatSession.query.filter_by(user_id=current_user_id)
            .order_by(ChatSession.updated_at.desc())
            .all()
        )
        return jsonify({"success": True, "sessions": [session.to_dict() for session in sessions]}), 200
    except Exception:
        logger.exception("Error retrieving user chat sessions")
        return jsonify({"success": False, "message": "Failed to get user sessions"}), 500


@chat_bp.route("/sessions/<session_id>", methods=["DELETE"])
def delete_session(session_id):
    try:
        session_id = _valid_session_id(session_id)
        if not session_id:
            return jsonify({"success": False, "message": "Invalid session_id."}), 400
        user_id = _optional_user_id()
        chat_session, error = _owned_session(session_id, user_id)
        if error:
            return error

        chat_service.clear_session_memory(session_id)
        from app import db
        db.session.delete(chat_session)
        db.session.commit()
        return jsonify({"success": True, "message": "Chat session deleted successfully"}), 200
    except PermissionError as exc:
        return jsonify({"success": False, "message": str(exc)}), 401
    except Exception:
        logger.exception("Error deleting chat session")
        return jsonify({"success": False, "message": "Failed to delete session"}), 500


@chat_bp.route("/sessions/<session_id>/clear", methods=["POST"])
def clear_session(session_id):
    try:
        session_id = _valid_session_id(session_id)
        if not session_id:
            return jsonify({"success": False, "message": "Invalid session_id."}), 400
        user_id = _optional_user_id()
        _, error = _owned_session(session_id, user_id)
        if error:
            return error

        from models.message import Message
        from app import db
        Message.query.filter_by(chat_session_id=session_id).delete()
        chat_service.clear_session_memory(session_id)
        db.session.commit()
        return jsonify({"success": True, "message": "Chat session cleared successfully"}), 200
    except PermissionError as exc:
        return jsonify({"success": False, "message": str(exc)}), 401
    except Exception:
        logger.exception("Error clearing chat session")
        return jsonify({"success": False, "message": "Failed to clear session"}), 500


@chat_bp.route("/health", methods=["GET"])
def chat_health():
    try:
        if not chat_service.initialized:
            chat_service.initialize()
        vector_stats = chat_service.vector_service.get_index_stats()
        return jsonify({
            "success": True,
            "status": "healthy",
            "services": {
                "chat_service": "initialized" if chat_service.initialized else "not_initialized",
                "vector_service": "initialized" if chat_service.vector_service.initialized else "not_initialized",
                "llm": "connected" if chat_service.llm else "not_connected",
            },
            "vector_stats": vector_stats,
        }), 200
    except Exception:
        logger.exception("Chat health check failed")
        return jsonify({"success": False, "status": "unhealthy",
                        "message": "Chat service is unavailable"}), 503
