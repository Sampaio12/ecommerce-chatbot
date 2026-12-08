"""Dependency-free source-contract tests for security-critical boundaries."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def source(path):
    return (ROOT / path).read_text(encoding="utf-8")

def function_node(tree, name):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError("Function not found: " + name)

class SecurityContractTests(unittest.TestCase):
    def test_product_mutations_require_admin_allowlist(self):
        tree = ast.parse(source("routes/product_routes.py"))
        for name in ("create_product", "update_product", "delete_product"):
            node = function_node(tree, name)
            decorators = [d.id for d in node.decorator_list if isinstance(d, ast.Name)]
            self.assertIn("admin_required", decorators, name)

    def test_admin_allowlist_is_configured_from_environment(self):
        self.assertIn("ADMIN_EMAILS", source("config.py"))
        self.assertIn("frozenset(", source("config.py"))
        self.assertIn("Administrator access required", source("routes/product_routes.py"))

    def test_production_requires_separate_strong_secrets_and_https_cors(self):
        app = source("app.py")
        config = source("config.py")
        self.assertIn('"production"', app)
        self.assertIn("at least 32 characters", app)
        self.assertIn("SECRET_KEY and JWT_SECRET_KEY must be different", app)
        self.assertIn("Production CORS origins must use HTTPS", app)
        production = config.split("class ProductionConfig", 1)[1]
        self.assertNotIn("SECRET_KEY =", production)
        self.assertNotIn("JWT_SECRET_KEY =", production)

    def test_cart_service_returns_structured_results_and_checks_stock(self):
        service = source("services/cart_service.py")
        routes = source("routes/cart_routes.py")
        self.assertIn('"cart_item": cart_item.to_dict()', service)
        self.assertIn("new_quantity > product.stock", service)
        self.assertIn("MAX_CART_QUANTITY = 100", service)
        self.assertIn("get_jwt_identity()", routes)
        self.assertNotIn("cart_item.to_dict()", routes)

    def test_chat_cart_tool_is_bound_to_authenticated_user(self):
        text = source("services/chat_service.py")
        self.assertIn("def create_tools(self, user_id: str = None)", text)
        self.assertIn("self._add_to_cart_tool(input_json, user_id)", text)
        self.assertIn("def _add_to_cart_tool(self, input_json: str, user_id: str)", text)
        self.assertNotIn('data.get("user_id"', text)

    def test_chat_sessions_are_owner_checked_and_message_size_is_bounded(self):
        routes = source("routes/chat_routes.py")
        config = source("config.py")
        self.assertIn("session.user_id != user_id", routes)
        self.assertIn("_valid_session_id", routes)
        self.assertIn(r"[a-z0-9]{16,64}", routes)
        self.assertIn("MAX_CHAT_MESSAGE_LENGTH", config)
        self.assertIn("Message is too long", routes)

    def test_registration_policy_is_at_least_twelve_characters(self):
        backend = source("routes/auth_routes.py")
        frontend = (ROOT.parent / "apps/web/app/register/page.tsx").read_text(encoding="utf-8")
        self.assertIn("12 <= len(password) <= 128", backend)
        self.assertIn("minLength={12}", frontend)
        self.assertIn("maxLength={128}", frontend)

    def test_chat_invalid_token_is_not_downgraded_to_guest(self):
        routes = source("routes/chat_routes.py")
        self.assertIn('if request.headers.get("Authorization")', routes)
        self.assertIn("raise PermissionError", routes)

if __name__ == "__main__":
    unittest.main()
