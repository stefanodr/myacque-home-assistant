"""HTTP view that serves the saved invoice PDFs to authenticated users."""

from __future__ import annotations

from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import HomeAssistant

from .coordinator import invoice_path, media_root


class InvoicePdfView(HomeAssistantView):
    """``/api/myacque/invoice/<contract>/<invoice>``.

    Needs a Home Assistant login or a signed link (``authSig``), so the PDFs, which
    contain personal data, are never public. The Home Assistant media browser cannot
    be used: it only handles audio, video and images.
    """

    url = "/api/myacque/invoice/{contract_pk}/{number}"
    name = "api:myacque:invoice"
    requires_auth = True

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize."""
        self._hass = hass

    async def get(self, request: web.Request, contract_pk: str, number: str) -> web.StreamResponse:
        """Serve one PDF."""
        path = invoice_path(media_root(self._hass), contract_pk, number)
        if path is None or not await self._hass.async_add_executor_job(path.is_file):
            raise web.HTTPNotFound
        return web.FileResponse(
            path,
            headers={
                "Content-Type": "application/pdf",
                "Content-Disposition": f'inline; filename="{path.name}"',
                "Cache-Control": "private, no-store",
            },
        )
