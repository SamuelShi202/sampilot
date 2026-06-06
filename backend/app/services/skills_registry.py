import importlib
import logging
from collections.abc import Callable
from pathlib import Path

from langchain_core.tools import StructuredTool, Tool


DEFAULT_DESCRIPTIONS = {
    "current_gmt_time": "Return current GMT time/date in format GMT:YYYY-MM-DD HH:mm:ss",
    "current_weather": "Return weather report by city name including clothes and go-out suggestion",
    "latest_hot_news": "Return latest 5 hot news from China Daily world with links and short descriptions",
    "rag_query": "Run RAG retrieval and answer generation. Input query and optional context_metadata json.",
}

DEFAULT_BINDINGS = {
    "current_gmt_time": {
        "module": "app.tools.datetime_tool",
        "function": "get_current_gmt_time",
        "tool_type": "text",
    },
    "current_weather": {
        "module": "app.tools.weather_tool",
        "function": "get_weather_report",
        "tool_type": "structured",
    },
    "latest_hot_news": {
        "module": "app.tools.news_tool",
        "function": "get_latest_hot_news",
        "tool_type": "text",
    },
    "rag_query": {
        "module": "app.tools.rag_tool",
        "function": "run_rag_query",
        "tool_type": "structured",
    },
}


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
                continue

            config = self._read_skill_config(skill_doc=skill_doc, skill_name=skill_name)
            if config is None:
                self.logger.debug("Skill config skipped", extra={"skill_name": skill_name})
                continue
            try:
                tool_obj = self._build_tool(config)
            except Exception as exc:  # noqa: BLE001
                self.load_errors.append(f"{skill_name}: {exc}")
                self.logger.debug("Skill build failed", extra={"skill_name": skill_name, "error": str(exc)})
                continue

            registry_name = str(config["skill_name"])
            self._register(registry_name, tool_obj)
            self.skill_bindings[registry_name] = {
                "name": config["skill_name"],
                "module": config["module"],
                "function": config["function"],
                "tool_type": config["tool_type"],
                "description": config["description"],
            }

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
        fallback_description = DEFAULT_DESCRIPTIONS.get(skill_name, skill_name)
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

        binding = DEFAULT_BINDINGS.get(normalized_skill_name, {})
        module = mapping.get("module") or binding.get("module", "")
        function = mapping.get("function") or binding.get("function", "")
        tool_type = str(mapping.get("tool_type") or binding.get("tool_type") or "text").lower()
        description = mapping.get("description", fallback_description)

        if not module or not function:
            self.load_errors.append(f"{skill_name}: {skill_doc.name} must define module/function or use a known built-in skill name")
            return None
        if tool_type not in {"text", "structured"}:
            self.load_errors.append(f"{skill_name}: unsupported tool_type {tool_type}")
            return None

        return {
            "skill_name": normalized_skill_name,
            "module": module,
            "function": function,
            "tool_type": tool_type,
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
                if key in {"name", "description", "skill_name", "module", "function", "tool_type"}:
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
            if key in {"name", "description", "skill_name", "module", "function", "tool_type"}:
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
