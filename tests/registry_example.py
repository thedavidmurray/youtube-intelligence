"""
Example usage of the YouTube Intelligence Video Registry

Demonstrates common workflows:
- Registering videos
- Managing processing lifecycle
- Tracking statistics
- Creating digests
"""

from datetime import datetime, timedelta
from registry import VideoRegistry, VideoMetadata


def example_basic_workflow():
    """Demonstrate basic video registration and processing workflow."""
    print("=== Basic Video Registration Workflow ===\n")

    # Initialize registry
    registry = VideoRegistry()

    # Register a new video
    video = VideoMetadata(
        video_id="dQw4w9WgXcQ",
        title="Example Educational Video",
        channel_id="UC38IQsAvIsxxjztdMZQtwHA",
        channel_name="Example Channel",
        published_at=datetime.now() - timedelta(days=2),
        duration_seconds=720,
        thumbnail_url="https://i.ytimg.com/vi/dQw4w9WgXcQ/maxresdefault.jpg",
        sources=["rss"]
    )

    is_new = registry.register_video(video)
    print(f"Video registered (new={is_new})")

    # Retrieve video
    retrieved = registry.get_video("dQw4w9WgXcQ")
    print(f"Retrieved video: {retrieved['title']}")
    print(f"Status: {retrieved['processing_status']}\n")


def example_processing_lifecycle():
    """Demonstrate complete processing lifecycle."""
    print("=== Processing Lifecycle ===\n")

    registry = VideoRegistry()

    # Get pending videos
    pending = registry.get_pending_videos(limit=1)
    if not pending:
        print("No pending videos\n")
        return

    video_id = pending[0]['video_id']
    print(f"Processing video: {video_id}")

    # Mark as started
    registry.mark_processing_started(video_id)
    print("Status: in_progress")

    # Simulate processing stages
    registry.log_processing(
        video_id,
        stage="fetch_metadata",
        status="success",
        duration_ms=1200,
        metadata={"api": "youtube"}
    )

    registry.log_processing(
        video_id,
        stage="fetch_transcript",
        status="success",
        duration_ms=3500,
        metadata={"source": "youtube_captions"}
    )

    registry.log_processing(
        video_id,
        stage="generate_summary",
        status="success",
        duration_ms=8200,
        metadata={"model": "claude-3-sonnet"}
    )

    # Mark as completed
    registry.mark_processing_completed(
        video_id,
        transcript_source="youtube",
        transcript_words=1847,
        summary_words=215
    )
    print("Status: completed\n")


def example_error_handling():
    """Demonstrate error handling and retries."""
    print("=== Error Handling ===\n")

    registry = VideoRegistry()

    # Register a video
    video = VideoMetadata(
        video_id="error_test",
        title="Video That Will Fail",
        sources=["rss"]
    )
    registry.register_video(video)

    # Mark as failed
    registry.update_status(
        "error_test",
        status="failed",
        error_message="API rate limit exceeded"
    )

    retrieved = registry.get_video("error_test")
    print(f"Failed video: {retrieved['title']}")
    print(f"Error: {retrieved['error_message']}")
    print(f"Retry count: {retrieved['retry_count']}\n")


def example_digest_generation():
    """Demonstrate weekly digest workflow."""
    print("=== Weekly Digest Generation ===\n")

    registry = VideoRegistry()

    # Get completed videos from last week
    week_ago = datetime.now() - timedelta(days=7)
    videos = registry.get_videos_for_digest(week_ago)

    print(f"Videos completed in last 7 days: {len(videos)}")

    if videos:
        # Record digest
        digest_id = registry.record_digest(
            week_start=week_ago,
            week_end=datetime.now(),
            videos_processed=len(videos),
            email_message_id="msg_abc123",
            html_content="<html><body>Weekly digest content</body></html>"
        )
        print(f"Digest recorded with ID: {digest_id}\n")


def example_statistics():
    """Show registry statistics."""
    print("=== Registry Statistics ===\n")

    registry = VideoRegistry()
    stats = registry.get_stats()

    print(f"Total videos: {stats['total_videos']}")
    print(f"Status breakdown:")
    for status, count in stats['status_counts'].items():
        print(f"  - {status}: {count}")

    if stats['avg_processing_duration_ms']:
        avg_seconds = stats['avg_processing_duration_ms'] / 1000
        print(f"Average processing time: {avg_seconds:.1f}s")

    print(f"Completed in last 7 days: {stats['recent_completed']}\n")


def example_channel_subscriptions():
    """Demonstrate channel subscription management."""
    print("=== Channel Subscriptions ===\n")

    registry = VideoRegistry()

    # Add subscriptions
    channels = [
        ("UC2C_jShtL725hvbm1arSV9w", "CGP Grey", "https://www.youtube.com/channel/UC2C_jShtL725hvbm1arSV9w", 1),
        ("UCsXVk37bltHxD1rDPwtNM8Q", "Kurzgesagt", "https://www.youtube.com/channel/UCsXVk37bltHxD1rDPwtNM8Q", 1),
        ("UC9-y-6csu5WGm29I7JiwpnA", "Computerphile", "https://www.youtube.com/channel/UC9-y-6csu5WGm29I7JiwpnA", 2),
    ]

    for channel_id, name, url, priority in channels:
        registry.add_subscription(
            channel_id=channel_id,
            channel_name=name,
            channel_url=url,
            priority=priority,
            enabled=True
        )

    # Get active subscriptions
    subs = registry.get_active_subscriptions()
    print(f"Active subscriptions: {len(subs)}")
    for sub in subs:
        print(f"  - {sub['channel_name']} (priority={sub['priority']})")
    print()


def example_stale_processing_recovery():
    """Demonstrate recovery from stale processing."""
    print("=== Stale Processing Recovery ===\n")

    registry = VideoRegistry()

    # Reset any stale processing (stuck for >60 minutes)
    reset_count = registry.reset_stale_processing(timeout_minutes=60)
    print(f"Reset {reset_count} stale videos back to pending\n")


if __name__ == "__main__":
    print("YouTube Intelligence Registry Examples\n")
    print("=" * 50)
    print()

    example_basic_workflow()
    example_processing_lifecycle()
    example_error_handling()
    example_digest_generation()
    example_statistics()
    example_channel_subscriptions()
    example_stale_processing_recovery()

    print("=" * 50)
    print("\nAll examples completed successfully!")
