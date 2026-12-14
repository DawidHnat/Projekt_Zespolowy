from alembic import context
from sqlalchemy import create_engine, pool

from app.core.models import Base
from app.core.settings import Settings
from app.modules.analytics import email_alerts as analytics_email_alerts  # noqa: F401
from app.modules.analytics import models as analytics_models  # noqa: F401
from app.modules.audit import models as audit_models  # noqa: F401
from app.modules.auth import models as auth_models  # noqa: F401
from app.modules.drivers import models as driver_models  # noqa: F401
from app.modules.fleet import documents as fleet_documents  # noqa: F401
from app.modules.fuel_cards import models as fuel_card_models  # noqa: F401
from app.modules.maintenance import models as maintenance_models  # noqa: F401
from app.modules.preferences import models as preference_models  # noqa: F401
from app.modules.trips import models as trip_models  # noqa: F401

url = Settings.from_environment().database_url
if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()
