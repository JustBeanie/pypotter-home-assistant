"""Regression tests for live events and displayed cast history."""

import json
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock

from custom_components.pypotter.client import ApiError, Instance
from custom_components.pypotter.runtime import Runtime


def cast(cast_id):
    return {
        "id": cast_id,
        "spell": "incendio",
        "confidence": 1.0,
        "source": "spell",
        "created_at": "2026-11-19T17:00:00+00:00",
    }


class RuntimeTests(IsolatedAsyncioTestCase):
    def setUp(self):
        self.client = AsyncMock()
        self.runtime = Runtime(self.client, Instance("wand", "wand", 4096, 8192))
        self.live = []
        self.runtime.subscribe(lambda event: self.live.append(event) if event else None)

    def test_only_new_live_casts_are_delivered(self):
        self.runtime.receive_cast(json.dumps(cast(1)), retained=True)
        self.runtime.receive_cast("not json", retained=False)
        self.runtime.receive_cast(json.dumps({**cast(1), "created_at": "invalid"}), retained=False)
        for cast_id in (1, 1, 2):
            self.runtime.receive_cast(json.dumps(cast(cast_id)), retained=False)
        self.assertEqual(self.live, [cast(1), cast(2)])
        self.assertEqual(self.runtime.history, [cast(2), cast(1)])

    async def test_history_recovery_does_not_deliver_events(self):
        self.client.request.side_effect = [["incendio"], {"items": [cast(1)]}]
        await self.runtime.refresh()
        self.assertEqual(self.runtime.history, [cast(1)])
        self.assertEqual(self.live, [])
        self.assertTrue(self.runtime.api_online)
        self.client.request.side_effect = ApiError(502, "Offline")
        await self.runtime.refresh()
        self.assertFalse(self.runtime.api_online)
        self.assertEqual(self.runtime.history, [cast(1)])

    async def test_history_refresh_preserves_cast_received_during_request(self):
        self.runtime.receive_cast(json.dumps(cast(2)), retained=False)
        self.client.request.side_effect = [["incendio"], {"items": [cast(1)]}]
        await self.runtime.refresh()
        self.assertEqual(self.runtime.history, [cast(2), cast(1)])
        self.assertEqual(self.live, [cast(2)])
