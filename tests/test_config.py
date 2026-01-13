#!/usr/bin/env python3
"""
Test script for YouTube Intelligence Pipeline configuration loader.
"""

from pathlib import Path
from youtube_intelligence.config import Config


def main():
    """Test configuration loading and validation."""
    print("Testing YouTube Intelligence Pipeline Configuration...")
    print("-" * 60)

    # Load configuration
    try:
        config = Config.load()
        print("✓ Configuration loaded successfully")
    except Exception as e:
        print(f"✗ Failed to load configuration: {e}")
        return 1

    # Test channel loading
    print(f"\n📺 Channels loaded: {len(config.channels)}")
    for channel in config.channels:
        status = "✓" if channel.enabled else "✗"
        print(f"  {status} {channel.name} (priority: {channel.priority})")
        print(f"     Categories: {', '.join(channel.categories)}")

    # Test enabled channels
    enabled = config.get_enabled_channels()
    print(f"\n✓ Enabled channels: {len(enabled)}")
    print("  Sorted by priority:")
    for channel in enabled:
        print(f"    {channel.priority}: {channel.name}")

    # Test category filtering
    print("\n📂 Channels by category:")
    test_categories = ["AI", "Science", "Math", "Physics"]
    for category in test_categories:
        channels = config.get_channels_by_category(category)
        if channels:
            print(f"  {category}: {', '.join(c.name for c in channels)}")

    # Test category keywords
    print("\n🔑 Category keywords:")
    for category_name, category_config in config.categories.items():
        keyword_count = len(category_config.keywords)
        sample_keywords = category_config.keywords[:3]
        print(f"  {category_name}: {keyword_count} keywords")
        print(f"    Sample: {', '.join(sample_keywords)}...")

    # Test settings
    print("\n⚙️  Pipeline Settings:")
    print(f"  Lookback days: {config.settings.lookback_days}")
    print(f"  Max videos per run: {config.settings.max_videos_per_run}")
    print(f"  Transcript timeout: {config.settings.transcript_timeout_seconds}s")
    print(f"  Chunk size: {config.settings.chunk_size_tokens} tokens")
    print(f"  Chunk overlap: {config.settings.chunk_overlap_tokens} tokens")

    # Test digest settings
    print("\n📧 Digest Settings:")
    print(f"  Day: {config.digest.day}")
    print(f"  Time: {config.digest.time}")
    print(f"  Recipient: {config.digest.recipient}")

    # Test paths
    print("\n📁 Directory Paths:")
    print(f"  Data: {config.data_dir}")
    print(f"  Vault: {config.vault_dir}")
    print(f"  Data exists: {config.data_dir.exists()}")
    print(f"  Vault exists: {config.vault_dir.exists()}")

    print("\n" + "-" * 60)
    print("✓ All configuration tests passed!")
    return 0


if __name__ == "__main__":
    exit(main())
