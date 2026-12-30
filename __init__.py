"""ComfyUI-AusBoss-H3-Studio: plan, make and fix a whole MiniMax H3 video in one node."""

from __future__ import annotations

import logging

from .nodes._frontend_cache import register_frontend_cache_guard
from .nodes.node_h3_studio import NODE_CLASS_MAPPINGS, NODE_DISPLAY_NAME_MAPPINGS

WEB_DIRECTORY = "./js"

register_frontend_cache_guard()

# ASCII only: a cp1252 console on Windows cannot print the pack's emoji.
logging.info("AusBoss H3 Studio | %d node(s) loaded", len(NODE_CLASS_MAPPINGS))

__all__ = ["NODE_CLASS_MAPPINGS", "NODE_DISPLAY_NAME_MAPPINGS", "WEB_DIRECTORY"]
