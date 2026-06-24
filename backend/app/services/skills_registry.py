import importlib
import logging
from collections.abc import Callable
from pathlib import Path

from langchain_core.tools import StructuredTool, Tool
from langchain_core.tools import tool

DEFAULT_DESCRIPTIONS = {
    "current_gmt_time": "Return current GMT time/date in format GMT:YYYY-MM-DD HH:mm:ss",
    "current_weather": "Return weather report by city name including clothes and go-out suggestion",
    "latest_hot_news": "Return latest 5 hot news from China Daily world with links and short descriptions",
    "rag_query": "Run RAG retrieval and answer generation. Input query and optional context_metadata json.",
}

@tool("load_skill")
def load_skill(skill_name: str) -> str:
    """Call this function to load the whole skill when needed. Pass the skill name, optional values: formaturloutput. After calling, returns the complete rules, tool list, and workflow of the skill"""
    # Read the complete SKILL.md content
    # Try subdirectory structure first (skills/skill_name/SKILL.md)
    print("load_skill called with full skill_name:", skill_name)
    skills_root = Path(__file__).resolve().parents[1] / "skills"
    full_md = skills_root / skill_name / "SKILL.md"
    
    if not full_md.exists():
        # Fallback: try legacy flat structure (skills/skill_name.md)
        full_md = skills_root / f"{skill_name}.md"
    
    if not full_md.exists():
        available = [item.name for item in skills_root.iterdir() if item.is_dir()]
        return f"Error: Skill '{skill_name}' does not exist. Available skills: {', '.join(available) if available else 'none'}"
    
    full_md_content = full_md.read_text(encoding="utf-8")
    # Append a tip: after loading, all tools under this skill can be used
    extra_tip = f"\n[Tip]Skill '{skill_name}' has been loaded."
    return full_md_content + extra_tip

class SkillsRegistry:
    def __init__(self) -> None:
        self.logger = logging.getLogger(__name__)
        self.skills: dict[str, object] = {}
        self.load_errors: list[str] = []
        self.loaded = False
        self.discovered_skills: list[str] = []
        self.skill_bindings: dict[str, dict] = {}
        self.skills_root = Path(__file__).resolve().parents[1] / "skills"

    def load_skills(self) -> None:
        self.logger.debug("SkillsRegistry.load_skills called", extra={"skills_root": str(self.skills_root)})
        self.skills = {}
        self.load_errors = []
        self.skill_bindings = {}

        self.discovered_skills = []
        if not self.skills_root.exists():
            self.load_errors.append(f"skills_root not found: {self.skills_root}")
            self.loaded = False
            self.logger.debug("Skills root not found", extra={"skills_root": str(self.skills_root)})
            return

        for skill_dir in sorted(self.skills_root.iterdir()):
            if not skill_dir.is_dir():
                continue
            skill_name = skill_dir.name
            self.discovered_skills.append(skill_name)
            skill_doc = self._find_skill_doc(skill_dir)
            if skill_doc is None:
                self.load_errors.append(f"{skill_name}: missing SKILL.md (or SKILLS.md)")
                self.discovered_skills.remove(skill_name)
                self.logger.debug("Skill document not found", extra={"skill_name": skill_name})
                continue

            config = self._read_skill_config(skill_doc=skill_doc, skill_name=skill_name)
            if config is None:
                self.discovered_skills.remove(skill_name)
                self.logger.debug("Skill config skipped", extra={"skill_name": skill_name})
                continue
            '''''
            try:
                tool_obj = self._build_tool(config)
            except Exception as exc:  # noqa: BLE001
                self.load_errors.append(f"{skill_name}: {exc}")
                self.logger.debug("Skill build failed", extra={"skill_name": skill_name, "error": str(exc)})
                continue
            '''

            registry_name = str(config["skill_name"])
            #self._register(registry_name, tool_obj)
            self.skill_bindings[registry_name] = {
                "name": config["skill_name"],
                "description": config["description"],
            }
            
            self.skills = self.skill_bindings

        self.loaded = len(self.load_errors) == 0
        self.logger.debug("SkillsRegistry.load_skills finished", extra={"loaded": self.loaded, "skill_count": len(self.skills), "errors": self.load_errors})

    def _find_skill_doc(self, skill_dir: Path) -> Path | None:
        primary = skill_dir / "SKILL.md"
        if primary.exists():
            return primary
        legacy = skill_dir / "SKILLS.md"
        if legacy.exists():
            return legacy
        return None

    @staticmethod
    def _normalize_skill_name(name: str) -> str:
        return name.strip().lower().replace("-", "_").replace(" ", "_")

    def _read_skill_config(self, skill_doc: Path, skill_name: str) -> dict | None:
        try:
            text = skill_doc.read_text(encoding="utf-8").strip()
        except Exception:  # noqa: BLE001
            self.load_errors.append(f"{skill_name}: failed to read {skill_doc.name}")
            return None
        if not text:
            self.load_errors.append(f"{skill_name}: empty {skill_doc.name}")
            return None

        mapping = self._read_metadata(text)

        raw_skill_name = mapping.get("name") or mapping.get("skill_name") or skill_name
        normalized_skill_name = self._normalize_skill_name(raw_skill_name)

        description = mapping.get("description")

        return {
            "skill_name": normalized_skill_name,
            "description": description,
        }

    @staticmethod
    def _read_metadata(text: str) -> dict[str, str]:
        mapping: dict[str, str] = {}
        frontmatter = SkillsRegistry._extract_frontmatter(text)
        if frontmatter:
            lines = [line.strip() for line in frontmatter.splitlines() if line.strip()]
            for line in lines:
                if ":" not in line:
                    continue
                key, value = line.split(":", 1)
                key = key.strip().lower()
                value = value.strip().strip('"').strip("'")
                if key in {"name", "description"}:
                    mapping[key] = value
            return mapping

        lines = [line.strip() for line in text.splitlines() if line.strip()]
        for line in lines:
            if line.startswith("#") or line.startswith("-"):
                continue
            if ":" not in line:
                continue
            key, value = line.split(":", 1)
            key = key.strip().lower()
            value = value.strip().strip('"').strip("'")
            if key in {"name", "description"}:
                mapping[key] = value
        return mapping

    @staticmethod
    def _extract_frontmatter(text: str) -> str:
        lines = text.splitlines()
        if not lines or lines[0].strip() != "---":
            return ""

        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                return "\n".join(lines[1:idx])
        return ""

    @staticmethod
    def _load_callable(module_path: str, function_name: str) -> Callable:
        module = importlib.import_module(module_path)
        func = getattr(module, function_name)
        if not callable(func):
            raise TypeError(f"{module_path}.{function_name} is not callable")
        return func

    def _build_tool(self, config: dict) -> object:
        skill_name = str(config["skill_name"])
        description = str(config["description"])
        function = self._load_callable(str(config["module"]), str(config["function"]))
        if config["tool_type"] == "structured":
            return StructuredTool.from_function(name=skill_name, description=description, func=function)
        return Tool.from_function(name=skill_name, description=description, func=function)

    def _register(self, name: str, tool_obj: object) -> None:
        try:
            self.skills[name] = tool_obj
        except Exception as exc:  # noqa: BLE001
            self.load_errors.append(f"{name}: {exc}")

    def get(self, name: str) -> object | None:
        return self.skills.get(name)

    def diagnostics(self) -> dict:
        return {
            "loaded": self.loaded,
            "skill_count": len(self.skills),
            "skills": sorted(self.skills.keys()),
            "discovered_skills": self.discovered_skills,
            "skill_bindings": self.skill_bindings,
            "skills_root": str(self.skills_root),
            "load_errors": self.load_errors,
        }

    def llm_router_skills(self) -> list[dict]:
        result: list[dict] = []
        for binding in self.skill_bindings.values():
            name = str(binding.get("name", "")).strip()
            if not name:
                continue
            result.append(
                {
                    "name": name,
                    "description": str(binding.get("description", "")).strip(),
                }
            )
        return result


skills_registry = SkillsRegistry()
