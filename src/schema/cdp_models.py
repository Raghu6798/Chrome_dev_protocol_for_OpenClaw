from pydantic import BaseModel
from typing import List, Dict, Optional, Any

class TabInfo(BaseModel):
    title: str
    url: str
    ws: str
    id: str

class PageState(BaseModel):
    """Compact, LLM-friendly snapshot of the page."""
    url: str
    title: str
    inputs: List[Dict[str, Any]]       # {"id", "name", "type", "placeholder", "value", "selector"}
    buttons: List[Dict[str, Any]]      # {"text", "selector"}
    links: List[Dict[str, Any]]        # {"text", "href", "selector"}
    headings: List[str]                # h1–h3 visible text
    body_preview: str                  # first 800 chars of visible text

    def to_prompt(self) -> str:
        """Serialize to a compact string for the LLM context."""
        lines = [
            f"URL: {self.url}",
            f"Title: {self.title}",
            "",
            "=== INPUTS ===",
        ]
        for el in self.inputs:
            lines.append(
                f"  [{el['selector']}] type={el['type']} "
                f"placeholder=\"{el['placeholder']}\" value=\"{el['value']}\""
            )
        lines.append("\n=== BUTTONS ===")
        for el in self.buttons:
            lines.append(f"  [{el['selector']}] \"{el['text']}\"")
        lines.append("\n=== LINKS ===")
        for el in self.links[:20]:   # cap at 20 to save tokens
            lines.append(f"  [{el['selector']}] \"{el['text']}\" → {el['href']}")
        lines.append("\n=== HEADINGS ===")
        lines.extend(f"  {h}" for h in self.headings)
        lines.append(f"\n=== BODY PREVIEW ===\n{self.body_preview}")
        return "\n".join(lines)

class Action(BaseModel):
    """
    Structured action emitted by the LLM.
    """
    action: str
    reason: str
    selector: Optional[str] = None
    text: Optional[str] = None
    url: Optional[str] = None
    pixels: int = 300

    @staticmethod
    def from_dict(d: dict) -> "Action":
        return Action.model_validate(d)
