from managed_deepagents import define_deep_agent

from middleware.requirements_harness import (
    DefaultRubricMiddleware,
    requirements_rubric_middleware,
)
from tools.tavily_search import tavily_prompt, tavily_web_search

agent = define_deep_agent(
    name="loop-engineering",
    model="openai:gpt-6-luna",
    tools=[tavily_prompt, tavily_web_search],
    middleware=[
        DefaultRubricMiddleware(),
        requirements_rubric_middleware,
    ],
)
