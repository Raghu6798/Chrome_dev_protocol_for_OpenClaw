import os
import time
import asyncio
import subprocess
import uuid
from dotenv import load_dotenv

from src.utils.logger import get_logger
from src.utils.ui import print_welcome_banner, print_agent_response
from src.core.agent.graph import get_agent
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

load_dotenv()

# Build the global agent builder accessible for standard langgraph execution if defined via config
agent = get_agent()
log = get_logger()

async def main():
    builder = agent
    thread_id = str(uuid.uuid4())   
    async with AsyncSqliteSaver.from_conn_string(":memory:") as memory:
        agent_executor = builder.compile(checkpointer=memory)    
        while True:
            query = input("Enter your query: ")

            try:
                result = await agent_executor.ainvoke(
                    {"messages":[{"role":"user","content":query}]}, 
                    config={"configurable": {"thread_id": thread_id}}
                )
                final_resp = result["messages"][-1].content
                print_agent_response(final_resp)
                    
            except Exception as e:
                log.exception(f"Error while processing {thread_id}: {e}")

if __name__ == "__main__":
    brave_path = r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe"
    subprocess.Popen([brave_path, "--remote-debugging-port=9222"])
    print_welcome_banner()
    print("Browser starting... (Waiting 5s for CDP)")
    time.sleep(5)
    asyncio.run(main())
