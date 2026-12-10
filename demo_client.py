"""Small client that talks to mcp_server.py the way an AI app would.

Run:  python demo_client.py
It starts the server, lists the tools and calls each one once.
"""
import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    server = StdioServerParameters(command=sys.executable, args=["mcp_server.py"])
    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            print("Tools offered by the server:")
            for tool in tools.tools:
                print(" -", tool.name)

            calls = [
                ("kpi_summary", {}),
                ("unsold_by_weekday", {}),
                ("top_unsold_dishes", {"limit": 3, "weekday": "Friday"}),
                ("data_quality_report", {}),
            ]
            for name, arguments in calls:
                result = await session.call_tool(name, arguments)
                print(f"\n{name} {arguments}")
                for part in result.content:
                    print(part.text)


asyncio.run(main())
