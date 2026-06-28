import asyncio
import importlib
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


os.environ.setdefault("CLIENT_ID", "test-client-id")
os.environ.setdefault("CLIENT_SECRET", "test-client-secret")


server = importlib.import_module("server")


class FakeStravaAPI:
    def __init__(self):
        self.calls = []

    async def get_activities(self, limit=200, sport_type=None):
        self.calls.append({"limit": limit, "sport_type": sport_type})
        activities = [
            {
                "name": "Morning Run",
                "type": "Run",
                "distance": 12345.6,
                "moving_time": 3600,
                "total_elevation_gain": 120,
                "start_date": "2024-05-01T08:00:00Z",
                "average_speed": 3.43,
                "max_speed": 5.5,
            },
            {
                "name": "Long Ride",
                "type": "Ride",
                "distance": 54321.0,
                "moving_time": 7200,
                "total_elevation_gain": 800,
                "start_date": "2024-04-20T09:00:00Z",
                "average_speed": 7.54,
                "max_speed": 12.0,
            },
        ]
        if sport_type:
            activities = [
                activity
                for activity in activities
                if activity["type"].lower() == sport_type.lower()
            ]
        return activities[:limit]


class SimpleMCPServerIsolationTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.original_strava_api = server.strava_api
        self.fake_strava_api = FakeStravaAPI()
        server.strava_api = self.fake_strava_api
        self.mcp = server.SimpleMCPServer()

    def tearDown(self):
        server.strava_api = self.original_strava_api

    async def test_initialize_returns_capabilities_without_calling_strava(self):
        response = await self.mcp.handle_request(
            {"jsonrpc": "2.0", "id": 10, "method": "initialize", "params": {}}
        )

        self.assertEqual(response["jsonrpc"], "2.0")
        self.assertEqual(response["id"], 10)
        self.assertEqual(
            response["result"],
            {
                "protocolVersion": "simple-mcp-1.0",
                "capabilities": {"tools": True},
            },
        )
        self.assertEqual(self.fake_strava_api.calls, [])

    async def test_tools_list_exposes_expected_tools_without_calling_strava(self):
        response = await self.mcp.handle_request(
            {"jsonrpc": "2.0", "id": 11, "method": "tools/list", "params": {}}
        )

        tool_names = [tool["name"] for tool in response["result"]["tools"]]
        self.assertEqual(tool_names, ["get_activities", "get_activity_stats"])
        self.assertEqual(self.fake_strava_api.calls, [])

    async def test_get_activities_tool_formats_fake_activity_data(self):
        response = await self.mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 12,
                "method": "tools/call",
                "params": {
                    "name": "get_activities",
                    "arguments": {"limit": 1, "sport_type": "Run"},
                },
            }
        )

        text = response["result"]["content"][0]["text"]
        payload = json.loads(text)

        self.assertEqual(payload["total_count"], 1)
        self.assertEqual(payload["activities"][0]["name"], "Morning Run")
        self.assertEqual(payload["activities"][0]["distance_km"], 12.35)
        self.assertEqual(
            self.fake_strava_api.calls,
            [{"limit": 1, "sport_type": "Run"}],
        )

    async def test_get_activity_stats_tool_uses_fake_data(self):
        response = await self.mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 13,
                "method": "tools/call",
                "params": {"name": "get_activity_stats", "arguments": {}},
            }
        )

        text = response["result"]["content"][0]["text"]
        payload = json.loads(text)

        self.assertEqual(payload["total_activities"], 2)
        self.assertEqual(payload["activity_types"], {"Run": 1, "Ride": 1})
        self.assertEqual(payload["longest_activity"]["name"], "Long Ride")
        self.assertEqual(self.fake_strava_api.calls, [{"limit": 400, "sport_type": None}])

    async def test_unknown_tool_returns_json_rpc_error(self):
        response = await self.mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 14,
                "method": "tools/call",
                "params": {"name": "missing_tool", "arguments": {}},
            }
        )

        self.assertEqual(response["id"], 14)
        self.assertEqual(response["error"]["code"], -1)
        self.assertIn("Unknown tool: missing_tool", response["error"]["message"])


class ServerStdioSmokeTest(unittest.TestCase):
    def test_initialize_request_works_over_stdio(self):
        request = {"jsonrpc": "2.0", "id": 21, "method": "initialize", "params": {}}
        env = os.environ.copy()
        env["CLIENT_ID"] = "test-client-id"
        env["CLIENT_SECRET"] = "test-client-secret"
        env["PYTHONIOENCODING"] = "utf-8"

        proc = subprocess.run(
            [sys.executable, str(ROOT / "server.py")],
            input=json.dumps(request) + "\n",
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            timeout=10,
        )

        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [
            line
            for line in proc.stdout.splitlines()
            if line.strip()
        ]
        self.assertEqual(len(lines), 1)
        response = json.loads(lines[0])
        self.assertEqual(response["id"], 21)
        self.assertIn("result", response)


if __name__ == "__main__":
    unittest.main()
