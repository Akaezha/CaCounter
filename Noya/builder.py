import copy
import re

from Noya.models import KnowledgeTable
from app.logger import get_logger

logger = get_logger(__name__)

# Structural template taken from the reference workflow export the user provided
# (workflow-887a2b4c-....json). Only the fields the pipeline actually needs to vary
# are parameterized; everything else (model, channel/widget config, layout shape)
# is preserved exactly as in the reference export.
_WORKFLOW_TEMPLATE: dict = {
    "version": 3,
    "name": None,
    "description": None,
    "layout": {
        "agents": {"__AGENT_NAME__": {"x": 382.58036900369, "y": 75.68472324723245}},
        "channels": {
            "web": {"x": -139.554400801648, "y": -52.0631667885514},
            "test": {"x": -136.25, "y": 71.25},
        },
        "tools": {},
        "triggers": {},
        "sequences": {},
        "knowledge": {},
    },
    "agents": [
        {
            "name": "__AGENT_NAME__",
            "instructions": None,
            "model": "openai/gpt-5.6-luna",
            "config": {"mask_pii": True},
            "position": 0,
            "is_disabled": False,
            "stages": None,
            "variables": [],
            "tools": [],
            "knowledge": [],
        }
    ],
    "channels": [
        {
            "type": "test",
            "config": {"name": "Тестовый канал"},
            "position": 0,
            "is_disabled": False,
            "agent_name": "__AGENT_NAME__",
        },
        {
            "type": "web",
            "config": {
                "name": None,
                "delay_seconds": "3-6",
                "channel_prompt": None,
                "widget_settings": {
                    "lang": "ru",
                    "teaser": {"text": "", "enabled": False, "show_after_sec": 5},
                    "pre_chat": {
                        "title": "Укажите контакты, чтобы мы могли связаться с вами",
                        "fields": {"name": False, "email": False, "phone": False, "social": False},
                        "enabled": False,
                        "required": False,
                        "consent_required": True,
                    },
                    "analytics": [],
                    "appearance": {
                        "title": None,
                        "position": "bottom-right",
                        "subtitle": "Консультант on-line",
                        "dark_mode": "auto",
                        "font_size": "auto",
                        "avatar_url": None,
                        "mobile_mode": "sheet",
                        "bubble_color": "#2acf5c",
                        "bubble_icon_url": None,
                        "company_logo_url": None,
                    },
                    "ai_disclosure": {"text": "Отвечает AI", "enabled": False},
                    "open_behavior": {
                        "auto_open": {"enabled": True, "after_sec": 5},
                        "anti_nag_hours": 24,
                    },
                    "quick_replies": [],
                    "welcome_message": "Здравствуйте, я рада ответить на ваши вопросы!",
                    "origin_whitelist": [],
                },
                "first_message_delay_seconds": None,
            },
            "position": 0,
            "is_disabled": False,
            "agent_name": "__AGENT_NAME__",
        },
    ],
    "tools": [],
    "triggers": [],
    "sequences": [],
    "knowledge": [],
    "integrations": [],
}


def _slugify_agent_name(company_name: str) -> str:
    slug = re.sub(r"[^0-9a-zA-Zа-яА-ЯёЁ]+", "", company_name.lower())
    return slug or "agent"


def build_workflow_json(
    *,
    company_name: str,
    agent_instructions: str,
    tables: list[KnowledgeTable],
) -> dict:
    """Pure code, no LLM: assembles the final Noya workflow JSON from the reference
    template, following the "Джейсон" instructions — replace agent instructions,
    build the knowledge array, keep every other field as in the template, never
    invent new JSON fields.
    """
    workflow = copy.deepcopy(_WORKFLOW_TEMPLATE)
    agent_name = _slugify_agent_name(company_name)

    workflow["name"] = company_name

    agent = workflow["agents"][0]
    agent["name"] = agent_name
    agent["instructions"] = agent_instructions
    agent["knowledge"] = [table.name for table in tables]

    for channel in workflow["channels"]:
        channel["agent_name"] = agent_name
    workflow["channels"][1]["config"]["name"] = company_name
    workflow["channels"][1]["config"]["widget_settings"]["appearance"]["title"] = company_name

    workflow["layout"]["agents"] = {agent_name: {"x": 382.58036900369, "y": 75.68472324723245}}

    workflow["knowledge"] = [
        {
            "name": table.name,
            "description": table.description,
            "search_prompt": table.search_prompt,
            "has_photos": False,
        }
        for table in tables
    ]

    logger.info(
        f"Собран workflow JSON: агент={agent_name}, компания={company_name!r}, баз={len(tables)}"
    )
    return workflow
