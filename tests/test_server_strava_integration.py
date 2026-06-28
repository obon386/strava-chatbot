import importlib
import json
import os
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TOKEN_FILE = ROOT / ".strava_tokens.json"


def integration_enabled():
    return os.getenv("RUN_STRAVA_INTEGRATION") == "1"


@unittest.skipUnless(
    integration_enabled(),
    "Set RUN_STRAVA_INTEGRATION=1 to run real Strava API tests.",
)
class StravaMCPIntegrationTest(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        if not TOKEN_FILE.exists():
            raise unittest.SkipTest(
                ".strava_tokens.json is required for non-interactive Strava tests."
            )

        cls.server = importlib.import_module("server")
        if not cls.server.strava_api.client_id:
            raise unittest.SkipTest("CLIENT_ID is required for Strava integration tests.")
        cls.original_authorize = cls.server.strava_api.oauth_manager.authorize
        cls.server.strava_api.oauth_manager.authorize = cls.fail_non_interactive_oauth

    @classmethod
    def tearDownClass(cls):
        if hasattr(cls, "original_authorize"):
            cls.server.strava_api.oauth_manager.authorize = cls.original_authorize

    @staticmethod
    def fail_non_interactive_oauth():
        raise RuntimeError(
            "Real Strava tests require an existing refreshable token file; "
            "interactive OAuth is disabled in tests."
        )

    # async def test_real_strava_api_returns_activities(self):
    #     activities = await self.server.strava_api.get_activities(limit=10000)

    #     print(f"Retrieved {len(activities)} activities from Strava API.")
    #     print("Sample activity:", activities[5] if activities else "No activities found.")

    #     self.assertIsInstance(activities, list)
    #     self.assertGreaterEqual(len(activities), 1)
    #     self.assertIn("id", activities[0])
    #     self.assertIn("start_date", activities[0])

    async def test_mcp_get_activities_tool_with_real_strava_api(self):
        mcp = self.server.SimpleMCPServer()

        response = await mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 101,
                "method": "tools/call",
                "params": {
                    "name": "get_activities",
                    "arguments": {"limit": 10},
                },
            }
        )

        self.assertEqual(response["jsonrpc"], "2.0")
        self.assertEqual(response["id"], 101)
        self.assertNotIn("error", response)

        text = response["result"]["content"][0]["text"]
        payload = json.loads(text)

        self.assertEqual(payload["total_count"], 1)
        self.assertEqual(payload["period"], "2022-2025")
        self.assertIn("name", payload["activities"][0])
        self.assertIn("distance_km", payload["activities"][0])


if __name__ == "__main__":
    unittest.main()
