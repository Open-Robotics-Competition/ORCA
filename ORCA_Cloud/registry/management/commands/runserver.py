"""Use ASGI for local development so HTTP and WebSocket clients share a port."""
import uvicorn
from django.core.management.commands.runserver import Command as RunServer


class Command(RunServer):
    def inner_run(self, *args, **options):
        self.check()
        self.check_migrations()
        from registry.asgi import application
        uvicorn.run(application, host=self.addr, port=int(self.port),
                    lifespan="off", workers=1, proxy_headers=False)
