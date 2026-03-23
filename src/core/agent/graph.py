from typing import TypedDict, Annotated, List
from langchain_core.messages import BaseMessage, SystemMessage
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from src.core.agent.tools import *
from src.core.agent.llm import get_llm
from src.utils.logger import get_logger

log = get_logger()

tools = [
    observe_page_tool,
    navigate_to,
    click_element,
    type_into_element,
    scroll_page,
    open_new_tab,
    fetch_all_active_tabs,
    switch_tab,
    open_url_tool
]

SYSTEM_PROMPT = """
You are a browser automation agent. You control a real Chrome browser.

    RULES:
    1. Always call observe_page_tool FIRST before deciding what to do.
    2. Only use selectors that appear in the observe_page_tool output. Never invent selectors.
    3. If an element is not visible, call scroll_page first, then observe again.
    4. If a click causes navigation, observe_page_tool will show the new page.
    5. Use open_new_tab for any action that might lose important current page content.
    6. If you lose track of which page you are on, call observe_page_tool.
    7. When the goal is complete, state it clearly and stop.
    8. Use `fetch_all_active_tabs` to see all open tabs and `switch_tab(tab_id)` to switch focus.

    WORKFLOW: observe → reason → act → observe → repeat until done.

    PRO TIP: If you can't find a direct link on a homepage (e.g. for Careers or About), try navigating directly (e.g. /careers, /about-us) or using search.
    """

class AgentState(TypedDict):
    messages: Annotated[List[BaseMessage], add_messages]

def get_agent():
    print("Browser agent ready!")
    def call_model(state: AgentState):
        messages = state["messages"]
        if not isinstance(messages[0], SystemMessage):
            messages = [SystemMessage(content=SYSTEM_PROMPT)] + messages
        
        model_with_tools = get_llm().bind_tools(tools)
        response = model_with_tools.invoke(messages)
        return {"messages": [response]}

    tool_node = ToolNode(tools)

    builder = StateGraph(AgentState)
    builder.add_node("llm", call_model)
    builder.add_node("tools", tool_node)
    builder.add_edge(START, "llm")

    builder.add_conditional_edges(
        "llm",
        lambda state: "tools" if state["messages"][-1].tool_calls else END,
    )

    builder.add_edge("tools", "llm")
    return builder
