from flask import Flask
from dotenv import load_dotenv

from .extensions import db, migrate, jwt, cors
from config import get_config

load_dotenv()


def create_app():
    app = Flask(__name__)
    app.config.from_object(get_config())
    app.url_map.strict_slashes = False

    # ── Extensões ─────────────────────────────────────────────────────────────
    db.init_app(app)
    migrate.init_app(app, db)
    jwt.init_app(app)
    cors.init_app(app, resources={r"/api/*": {
        "origins": app.config["CORS_ORIGINS"],
        "methods": ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        "allow_headers": ["Content-Type", "Authorization"],
        "supports_credentials": False,
    }})

    # ── Importa modelos para o Alembic detectar as tabelas ────────────────────
    with app.app_context():
        from .models import (  # noqa: F401
            user,
            purchase_order,
            product,
            order,
            invoice,
            route,
            master,
            audit_log,
        )

    # ── Blueprints ────────────────────────────────────────────────────────────
    from .blueprints.auth import bp as auth_bp
    from .blueprints.purchase_orders import bp as purchase_orders_bp
    from .blueprints.receiving import bp as receiving_bp
    from .blueprints.products import bp as products_bp
    from .blueprints.orders import bp as orders_bp
    from .blueprints.billing import bp as billing_bp
    from .blueprints.expedition import bp as expedition_bp
    from .blueprints.master_data import bp as master_data_bp

    app.register_blueprint(auth_bp,           url_prefix="/api/auth")
    app.register_blueprint(purchase_orders_bp, url_prefix="/api/purchase-orders")
    app.register_blueprint(receiving_bp,       url_prefix="/api/receiving")
    app.register_blueprint(products_bp,        url_prefix="/api/products")
    app.register_blueprint(orders_bp,          url_prefix="/api/orders")
    app.register_blueprint(billing_bp,         url_prefix="/api/billing")
    app.register_blueprint(expedition_bp,      url_prefix="/api/routes")
    app.register_blueprint(master_data_bp,     url_prefix="/api")

    # ── Health check ──────────────────────────────────────────────────────────
    @app.get("/api/health")
    def health():
        return {"status": "ok"}

    # ── Handler de erro 500 com detalhes ──────────────────────────────────────
    import traceback
    @app.errorhandler(500)
    def internal_error(e):
        tb = traceback.format_exc()
        app.logger.error(tb)
        return {"error": "Internal Server Error", "detail": str(e), "traceback": tb}, 500

    return app
