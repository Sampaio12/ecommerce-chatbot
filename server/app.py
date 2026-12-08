import os

from config import config
from dotenv import load_dotenv
from flask import Flask, jsonify
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from flask_migrate import Migrate
from models import db
from utils.logger_config import setup_logging

load_dotenv()

jwt = JWTManager()
migrate = Migrate()


def create_app(config_name=None):
    if config_name is None:
        config_name = os.environ.get("FLASK_ENV", "production").lower()
    if config_name not in config:
        raise ValueError("Unsupported FLASK_ENV. Use development or production.")

    app = Flask(__name__)
    app.config.from_object(config[config_name])

    if config_name == "production":
        for setting in ("SECRET_KEY", "JWT_SECRET_KEY"):
            value = app.config.get(setting)
            if not isinstance(value, str) or len(value) < 32 or value.startswith("dev-only-"):
                raise RuntimeError(f"{setting} must be a unique, strong secret of at least 32 characters in production.")
        if app.config.get("SECRET_KEY") == app.config.get("JWT_SECRET_KEY"):
            raise RuntimeError("SECRET_KEY and JWT_SECRET_KEY must be different values.")
        origins = app.config.get("CORS_ORIGINS", ())
        if not origins or "*" in origins:
            raise RuntimeError("FRONTEND_URL must contain an explicit production origin allowlist.")
        if any(origin.startswith("http://") for origin in origins):
            raise RuntimeError("Production CORS origins must use HTTPS.")
        for setting in ("GOOGLE_API_KEY", "PINECONE_API_KEY"):
            if not app.config.get(setting):
                raise RuntimeError(f"{setting} must be configured for production AI services.")

    db.init_app(app)
    jwt.init_app(app)
    migrate.init_app(app, db)

    CORS(
        app,
        resources={r"/api/*": {"origins": list(app.config["CORS_ORIGINS"])}},
        supports_credentials=False,
    )
    setup_logging(app)

    from routes import register_routes

    register_routes(app)

    @jwt.token_in_blocklist_loader
    def token_belongs_to_active_user(jwt_header, jwt_payload):
        """Reject access and refresh tokens for deleted/deactivated accounts."""
        from models.user import User

        user_id = jwt_payload.get("sub")
        if not user_id:
            return True
        user = db.session.get(User, user_id)
        return user is None or not user.is_active

    @app.after_request
    def set_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        return response

    @app.errorhandler(404)
    def not_found(error):
        return jsonify({"success": False, "message": "Resource not found"}), 404

    @app.errorhandler(500)
    def internal_error(error):
        app.logger.error("Internal server error: %s", str(error))
        return jsonify({"success": False, "message": "Internal server error"}), 500

    @app.errorhandler(400)
    def bad_request(error):
        return jsonify({"success": False, "message": "Bad request"}), 400

    @jwt.expired_token_loader
    def expired_token_callback(jwt_header, jwt_payload):
        return jsonify({"success": False, "message": "Token has expired"}), 401

    @jwt.invalid_token_loader
    def invalid_token_callback(error):
        return jsonify({"success": False, "message": "Invalid token"}), 401

    @jwt.unauthorized_loader
    def missing_token_callback(error):
        return jsonify({"success": False, "message": "Authorization token is required"}), 401

    @app.route("/api/health", methods=["GET"])
    def health_check():
        return jsonify({"success": True, "status": "healthy",
                        "message": "E-commerce Chatbot API is running"}), 200

    if app.config.get("AUTO_INIT_DATABASE"):
        @app.before_request
        def initialize_database():
            """Initialize and seed only in development; production uses migrations."""
            app.before_request_funcs[None].remove(initialize_database)
            try:
                db.create_all()
                from utils.database_seeder import DatabaseSeeder
                DatabaseSeeder(db).seed_products()
                app.logger.info("Development database initialized successfully")
            except Exception:
                app.logger.exception("Development database initialization failed")
                raise

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(
        host="0.0.0.0",
        port=port,
        debug=bool(app.config.get("DEBUG", False)),
        threaded=True,
    )
