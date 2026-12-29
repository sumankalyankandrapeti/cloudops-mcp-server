import asyncio
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    server_params = StdioServerParameters(
        command=sys.executable,
        args=["server.py"],
        env={"ALLOW_WRITE": "false"},
    )

    async with stdio_client(server_params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()

            tools = await session.list_tools()
            print("Discovered Tools:", [t.name for t in tools.tools])

            resources = await session.list_resources()
            print("Discovered Resources:", [str(r.uri) for r in resources.resources])

            prompts = await session.list_prompts()
            print("Discovered Prompts:", [p.name for p in prompts.prompts])

            incidents = await session.call_tool("list_active_incidents", {})
            print("\nIncidents Result:\n", incidents.content[0].text)

            metrics = await session.call_tool("get_service_metrics", {"service_name": "payments-api"})
            print("\nMetrics Result:\n", metrics.content[0].text)

            services_res = await session.read_resource("cloudops://services")
            print("\nResource cloudops://services:\n", services_res.contents[0].text)


if __name__ == "__main__":
    asyncio.run(main())