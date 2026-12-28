"""LIA 2.0 — NTOC/PI intelligence system (foundation).

No pretrained models, no external LLM APIs, no training. Explicit
algorithms, structured knowledge, template intelligence, rule reasoning.
"""
from .engine import LiaEngine, Response
from .knowledge import Fact, KnowledgeBase
from .reasoning import Effort, Reasoner
from .templates import Template, TemplateStore

__version__ = "2.0.0-alpha.36"
__all__ = ["LiaEngine", "Response", "Fact", "KnowledgeBase",
           "Effort", "Reasoner", "Template", "TemplateStore", "__version__"]
