"""
Tests for prompt customization system.

Verifies:
- Default prompts load correctly
- Tenant overrides work
- Variable interpolation functions
- Missing prompts handled gracefully
"""

import os
import tempfile
import pytest
from pathlib import Path

from youtube_intelligence.prompts import PromptTemplate, get_prompt, clear_cache


def test_load_default_prompts():
    """Test loading default prompts from shared configuration."""
    template = PromptTemplate()

    # Verify default prompts exist
    assert template.has_prompt("fact_extraction_prompt")
    assert template.has_prompt("summary_prompt")

    # Verify they contain expected content
    fact_prompt = template.get_prompt("fact_extraction_prompt")
    assert "key facts" in fact_prompt.lower()
    assert "{chunk_text}" in fact_prompt


def test_variable_interpolation():
    """Test template variable interpolation."""
    template = PromptTemplate()

    # Get prompt with variables
    prompt = template.get_prompt(
        "fact_extraction_prompt",
        variables={"chunk_text": "This is test transcript text"}
    )

    # Verify variable was substituted
    assert "This is test transcript text" in prompt
    assert "{chunk_text}" not in prompt


def test_missing_variable_raises_error():
    """Test that missing variables raise clear errors."""
    template = PromptTemplate()

    with pytest.raises(ValueError, match="Missing variable"):
        # Should raise ValueError with helpful message about missing variable
        template.get_prompt(
            "fact_extraction_prompt",
            variables={"wrong_var": "value"}  # Missing chunk_text
        )


def test_missing_prompt_raises_error():
    """Test that missing prompts raise clear errors."""
    template = PromptTemplate()

    with pytest.raises(KeyError, match="not found"):
        template.get_prompt("nonexistent_prompt")


def test_missing_prompt_with_fallback():
    """Test fallback mechanism for missing prompts."""
    template = PromptTemplate()

    fallback_text = "This is a fallback prompt"
    prompt = template.get_prompt(
        "nonexistent_prompt",
        fallback=fallback_text
    )

    assert prompt == fallback_text


def test_tenant_override(tmp_path):
    """Test tenant-specific prompt overrides."""
    # Create tenant directory structure
    tenant_id = "test-tenant"
    tenant_dir = tmp_path / "tenants" / tenant_id / "config"
    tenant_dir.mkdir(parents=True)

    # Create custom tenant prompts
    custom_prompts = {
        "fact_extraction_prompt": "CUSTOM FACT EXTRACTION: {chunk_text}",
        "summary_prompt": "CUSTOM SUMMARY: {title} by {channel}"
    }

    import yaml
    prompts_file = tenant_dir / "prompts.yaml"
    with open(prompts_file, 'w') as f:
        yaml.safe_dump(custom_prompts, f)

    # Create template with tenant override
    template = PromptTemplate(tenant_id=tenant_id, data_root=tmp_path)

    # Verify tenant override is used
    prompt = template.get_prompt("fact_extraction_prompt")
    assert "CUSTOM FACT EXTRACTION" in prompt

    # Verify it's marked as override
    assert template.is_tenant_override("fact_extraction_prompt")


def test_partial_tenant_override(tmp_path):
    """Test that tenant can override some prompts while using defaults for others."""
    # Create tenant directory structure
    tenant_id = "test-tenant"
    tenant_dir = tmp_path / "tenants" / tenant_id / "config"
    tenant_dir.mkdir(parents=True)

    # Create custom tenant prompts (only override one prompt)
    custom_prompts = {
        "fact_extraction_prompt": "CUSTOM FACT EXTRACTION: {chunk_text}"
    }

    import yaml
    prompts_file = tenant_dir / "prompts.yaml"
    with open(prompts_file, 'w') as f:
        yaml.safe_dump(custom_prompts, f)

    # Create template with tenant override
    template = PromptTemplate(tenant_id=tenant_id, data_root=tmp_path)

    # Verify custom prompt is overridden
    assert template.is_tenant_override("fact_extraction_prompt")

    # Verify default prompts still work
    assert template.has_prompt("summary_prompt")
    assert not template.is_tenant_override("summary_prompt")


def test_list_prompts():
    """Test listing all available prompts."""
    template = PromptTemplate()

    prompts = template.list_prompts()

    assert isinstance(prompts, list)
    assert len(prompts) > 0
    assert "fact_extraction_prompt" in prompts
    assert "summary_prompt" in prompts


def test_get_prompt_info():
    """Test retrieving prompt metadata."""
    template = PromptTemplate()

    info = template.get_prompt_info("fact_extraction_prompt")

    assert info["name"] == "fact_extraction_prompt"
    assert info["exists"] is True
    assert "variables" in info
    assert "chunk_text" in info["variables"]


def test_convenience_function():
    """Test module-level convenience function."""
    clear_cache()  # Ensure clean state

    prompt = get_prompt(
        "fact_extraction_prompt",
        variables={"chunk_text": "Test text"}
    )

    assert "Test text" in prompt


def test_caching():
    """Test that prompt templates are cached."""
    clear_cache()

    template1 = PromptTemplate()
    template2 = PromptTemplate()

    # Should be the same object due to caching
    # Note: This only works with the get_prompt_template() function
    from youtube_intelligence.prompts import get_prompt_template
    cached1 = get_prompt_template()
    cached2 = get_prompt_template()

    assert cached1 is cached2


def test_reload():
    """Test reloading prompts from disk."""
    template = PromptTemplate()

    # Reload should not raise errors
    template.reload()

    # Prompts should still be available
    assert template.has_prompt("fact_extraction_prompt")


if __name__ == "__main__":
    # Run basic smoke tests
    print("Running prompt system smoke tests...")

    try:
        test_load_default_prompts()
        print("✓ Default prompts loaded")

        test_variable_interpolation()
        print("✓ Variable interpolation works")

        test_list_prompts()
        print("✓ Prompt listing works")

        print("\nAll smoke tests passed!")

    except Exception as e:
        print(f"\n✗ Smoke test failed: {e}")
        raise
