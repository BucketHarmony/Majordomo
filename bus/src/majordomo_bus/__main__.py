"""Allow `python -m majordomo_bus`."""
from majordomo_bus.config import Settings
from majordomo_bus.main import create_app
import uvicorn

settings = Settings()
app = create_app(settings)
uvicorn.run(app, host=settings.host, port=settings.port)
