from typing import List

import httpx

from app.providers.base import InteractiveButton, WhatsAppClient

# Meta deprecates old Graph API versions on a rolling ~2-year window - check
# https://developers.facebook.com/docs/graph-api/changelog if requests start
# failing with an "unsupported version" error and bump this.
GRAPH_API_BASE = "https://graph.facebook.com/v23.0"

# WhatsApp's own hard limits for interactive reply-button messages.
_MAX_BUTTONS = 3
_MAX_BUTTON_TITLE_LEN = 20
_MAX_TEXT_BODY_LEN = 4096


class MetaWhatsAppClient(WhatsAppClient):
    def __init__(self, access_token: str, phone_number_id: str):
        self._access_token = access_token
        self._phone_number_id = phone_number_id

    @property
    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._access_token}"}

    async def send_text_message(self, to: str, body: str) -> str:
        if len(body) > _MAX_TEXT_BODY_LEN:
            # Graph rejects longer bodies with a 400 - which used to lose the
            # whole reply after the pipeline had already finished.
            body = body[: _MAX_TEXT_BODY_LEN - 1] + "…"
        url = f"{GRAPH_API_BASE}/{self._phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"body": body},
        }
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(url, json=payload, headers=self._headers)
            response.raise_for_status()
            data = response.json()
        return data["messages"][0]["id"]

    async def send_interactive_buttons(self, to: str, body: str, buttons: List[InteractiveButton]) -> str:
        url = f"{GRAPH_API_BASE}/{self._phone_number_id}/messages"
        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": body},
                "action": {
                    "buttons": [
                        {
                            "type": "reply",
                            "reply": {"id": button.id, "title": button.title[:_MAX_BUTTON_TITLE_LEN]},
                        }
                        for button in buttons[:_MAX_BUTTONS]
                    ]
                },
            },
        }
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(url, json=payload, headers=self._headers)
            response.raise_for_status()
            data = response.json()
        return data["messages"][0]["id"]

    async def download_media(self, media_id: str) -> bytes:
        async with httpx.AsyncClient(timeout=15.0) as client:
            meta_response = await client.get(f"{GRAPH_API_BASE}/{media_id}", headers=self._headers)
            meta_response.raise_for_status()
            media_url = meta_response.json()["url"]

            media_response = await client.get(media_url, headers=self._headers)
            media_response.raise_for_status()
            return media_response.content

    async def mark_as_read(self, message_id: str) -> None:
        # Best-effort: a failure here (e.g. an already-expired message_id)
        # must never block the actual reply from being sent.
        url = f"{GRAPH_API_BASE}/{self._phone_number_id}/messages"
        payload = {"messaging_product": "whatsapp", "status": "read", "message_id": message_id}
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(url, json=payload, headers=self._headers)
                response.raise_for_status()
        except httpx.HTTPError:
            pass
