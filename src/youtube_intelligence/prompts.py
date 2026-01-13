"""
Prompt Template System for YouTube Intelligence Pipeline.

Provides a flexible prompt customization system with:
- Default prompts loaded from shared configuration
- Per-tenant prompt overrides
- Template variable interpolation
- Type-safe prompt retrieval

Prompt Hierarchy:
1. Tenant-specific prompts ({tenant_path}/config/prompts.yaml)
2. Default prompts (data/shared/default_prompts.yaml)
"""

import os
import logging
from pathlib import Path
from typing import Optional, Dict, Any
from functools import lru_cache

import yaml

from .config import get_project_root

logger = logging.getLogger(__name__)


class PromptTemplate:
    """
    Manages prompt templates with default and tenant-specific overrides.

    Supports variable interpolation using Python's str.format() syntax.
    Example: "Hello {name}" with variables={"name": "World"} -> "Hello World"
    """

    # Known prompt types (for validation and documentation)
    KNOWN_PROMPTS = {
        "fact_extraction_prompt": "Extract key facts from transcript chunks",
        "summary_prompt": "Generate comprehensive summary from facts",
        "entity_extraction_prompt": "Extract structured entities from transcript",
        "categorization_prompt": "Categorize video by content type"
    }

    def __init__(self, tenant_id: Optional[str] = None, data_root: Optional[Path] = None):
        """
        Initialize PromptTemplate system.

        Args:
            tenant_id: Optional tenant identifier for loading tenant-specific prompts
            data_root: Optional data root directory (defaults to DATA_ROOT env var or /data)
        """
        self.tenant_id = tenant_id or os.environ.get("TENANT_ID")

        # Determine data root
        if data_root:
            self.data_root = Path(data_root)
        elif os.environ.get("DATA_ROOT"):
            self.data_root = Path(os.environ["DATA_ROOT"])
        else:
            self.data_root = Path("/data")

        # Load prompts
        self.default_prompts = self._load_default_prompts()
        self.tenant_prompts = self._load_tenant_prompts() if self.tenant_id else {}

        # Merge prompts (tenant overrides defaults)
        self.prompts = {**self.default_prompts, **self.tenant_prompts}

        logger.info(
            f"Initialized PromptTemplate: {len(self.default_prompts)} defaults, "
            f"{len(self.tenant_prompts)} tenant overrides"
        )

    def _load_default_prompts(self) -> Dict[str, str]:
        """
        Load default prompts from shared configuration.

        Returns:
            Dict mapping prompt names to template strings

        Raises:
            FileNotFoundError: If default prompts file doesn't exist
            ValueError: If prompts file is invalid YAML
        """
        # Try multiple possible locations for default prompts
        possible_paths = [
            self.data_root / "shared" / "default_prompts.yaml",
            get_project_root() / "data" / "shared" / "default_prompts.yaml"
        ]

        for prompts_path in possible_paths:
            if prompts_path.exists():
                logger.debug(f"Loading default prompts from {prompts_path}")
                try:
                    with open(prompts_path, 'r', encoding='utf-8') as f:
                        prompts = yaml.safe_load(f)

                    if not isinstance(prompts, dict):
                        logger.warning(f"Invalid prompts format in {prompts_path}, using empty dict")
                        prompts = {}

                    logger.info(f"Loaded {len(prompts)} default prompts from {prompts_path}")
                    return prompts

                except yaml.YAMLError as e:
                    logger.error(f"Failed to parse default prompts: {e}")
                    raise ValueError(f"Invalid YAML in default prompts: {e}")

        # If no default prompts found, log warning and return empty dict
        logger.warning("No default prompts file found, using empty defaults")
        return {}

    def _load_tenant_prompts(self) -> Dict[str, str]:
        """
        Load tenant-specific prompt overrides.

        Returns:
            Dict mapping prompt names to template strings (empty if no overrides)
        """
        if not self.tenant_id:
            return {}

        tenant_prompts_path = self.data_root / "tenants" / self.tenant_id / "config" / "prompts.yaml"

        if not tenant_prompts_path.exists():
            logger.debug(f"No tenant prompts found at {tenant_prompts_path}")
            return {}

        try:
            with open(tenant_prompts_path, 'r', encoding='utf-8') as f:
                prompts = yaml.safe_load(f)

            if not isinstance(prompts, dict):
                logger.warning(f"Invalid tenant prompts format, ignoring")
                return {}

            logger.info(
                f"Loaded {len(prompts)} tenant prompt overrides from {tenant_prompts_path}"
            )
            return prompts

        except yaml.YAMLError as e:
            logger.error(f"Failed to parse tenant prompts: {e}")
            return {}
        except Exception as e:
            logger.error(f"Unexpected error loading tenant prompts: {e}")
            return {}

    def get_prompt(
        self,
        prompt_name: str,
        variables: Optional[Dict[str, Any]] = None,
        fallback: Optional[str] = None
    ) -> str:
        """
        Get a prompt template with optional variable interpolation.

        Args:
            prompt_name: Name of the prompt (e.g., "summary_prompt")
            variables: Optional dict of variables for template interpolation
            fallback: Optional fallback prompt if prompt_name not found

        Returns:
            Formatted prompt string

        Raises:
            KeyError: If prompt_name not found and no fallback provided
            ValueError: If template interpolation fails
        """
        # Get template
        template = self.prompts.get(prompt_name)

        if template is None:
            if fallback is not None:
                logger.warning(f"Prompt '{prompt_name}' not found, using fallback")
                template = fallback
            else:
                available = ", ".join(self.prompts.keys())
                raise KeyError(
                    f"Prompt '{prompt_name}' not found. Available prompts: {available}"
                )

        # Apply variable interpolation if provided
        if variables:
            try:
                return template.format(**variables)
            except KeyError as e:
                raise ValueError(
                    f"Missing variable {e} for prompt '{prompt_name}'. "
                    f"Required: {self._extract_template_vars(template)}"
                )
            except Exception as e:
                raise ValueError(f"Failed to interpolate prompt '{prompt_name}': {e}")

        return template

    def has_prompt(self, prompt_name: str) -> bool:
        """Check if a prompt exists."""
        return prompt_name in self.prompts

    def list_prompts(self) -> list[str]:
        """Get list of all available prompt names."""
        return list(self.prompts.keys())

    def is_tenant_override(self, prompt_name: str) -> bool:
        """Check if a prompt has been overridden by tenant configuration."""
        return prompt_name in self.tenant_prompts

    def get_prompt_info(self, prompt_name: str) -> Dict[str, Any]:
        """
        Get metadata about a prompt.

        Args:
            prompt_name: Name of the prompt

        Returns:
            Dict with keys: name, exists, is_override, description, variables
        """
        exists = self.has_prompt(prompt_name)

        info = {
            "name": prompt_name,
            "exists": exists,
            "is_override": self.is_tenant_override(prompt_name),
            "description": self.KNOWN_PROMPTS.get(prompt_name, "Custom prompt"),
        }

        if exists:
            template = self.prompts[prompt_name]
            info["variables"] = self._extract_template_vars(template)
            info["length"] = len(template)

        return info

    @staticmethod
    def _extract_template_vars(template: str) -> list[str]:
        """
        Extract variable names from a template string.

        Args:
            template: Template string with {variable} placeholders

        Returns:
            List of variable names
        """
        import re
        # Match {variable_name} patterns
        return re.findall(r'\{(\w+)\}', template)

    def reload(self) -> None:
        """Reload prompts from disk (useful for development/testing)."""
        self.default_prompts = self._load_default_prompts()
        self.tenant_prompts = self._load_tenant_prompts() if self.tenant_id else {}
        self.prompts = {**self.default_prompts, **self.tenant_prompts}
        logger.info("Reloaded prompts from disk")


# Module-level cache for prompt templates (per tenant)
_prompt_cache: Dict[Optional[str], PromptTemplate] = {}


@lru_cache(maxsize=10)
def get_prompt_template(tenant_id: Optional[str] = None) -> PromptTemplate:
    """
    Get a cached PromptTemplate instance.

    Creates and caches PromptTemplate instances per tenant for efficient reuse.

    Args:
        tenant_id: Optional tenant identifier (defaults to TENANT_ID env var)

    Returns:
        PromptTemplate instance
    """
    tenant_id = tenant_id or os.environ.get("TENANT_ID")

    if tenant_id not in _prompt_cache:
        _prompt_cache[tenant_id] = PromptTemplate(tenant_id=tenant_id)

    return _prompt_cache[tenant_id]


def get_prompt(
    prompt_name: str,
    variables: Optional[Dict[str, Any]] = None,
    tenant_id: Optional[str] = None,
    fallback: Optional[str] = None
) -> str:
    """
    Convenience function to get a prompt with interpolation.

    Args:
        prompt_name: Name of the prompt
        variables: Optional variables for template interpolation
        tenant_id: Optional tenant identifier
        fallback: Optional fallback prompt if not found

    Returns:
        Formatted prompt string

    Raises:
        KeyError: If prompt not found and no fallback provided
        ValueError: If template interpolation fails
    """
    template = get_prompt_template(tenant_id=tenant_id)
    return template.get_prompt(prompt_name, variables=variables, fallback=fallback)


def clear_cache() -> None:
    """Clear the prompt template cache (useful for testing)."""
    global _prompt_cache
    _prompt_cache.clear()
    get_prompt_template.cache_clear()
    logger.debug("Cleared prompt template cache")
