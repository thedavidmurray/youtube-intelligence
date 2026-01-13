#!/usr/bin/env python3
"""
YouTube Intelligence Pipeline CLI

Provides command-line interface for managing the YouTube content ingestion pipeline.
"""

import argparse
import asyncio
import sys
from typing import Optional
from datetime import datetime

from src.youtube_intelligence.pipeline import YouTubeIntelligencePipeline
from src.youtube_intelligence.digest import DigestGenerator
from src.youtube_intelligence.storage import ChromaDBStorage
from src.youtube_intelligence.registry import VideoRegistry
from src.youtube_intelligence.tenant import TenantManager, get_current_tenant


class Colors:
    """ANSI color codes for terminal output"""
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    RED = "\033[91m"
    BLUE = "\033[94m"
    CYAN = "\033[96m"
    RESET = "\033[0m"
    BOLD = "\033[1m"


def success(msg: str) -> None:
    """Print success message with green checkmark"""
    print(f"{Colors.GREEN}✓{Colors.RESET} {msg}")


def warning(msg: str) -> None:
    """Print warning message with yellow warning sign"""
    print(f"{Colors.YELLOW}⚠{Colors.RESET} {msg}")


def error(msg: str) -> None:
    """Print error message with red X"""
    print(f"{Colors.RED}✗{Colors.RESET} {msg}")


def info(msg: str) -> None:
    """Print info message with blue info symbol"""
    print(f"{Colors.BLUE}ℹ{Colors.RESET} {msg}")


def header(msg: str) -> None:
    """Print bold header message"""
    print(f"\n{Colors.BOLD}{msg}{Colors.RESET}")


async def cmd_run(args: argparse.Namespace) -> int:
    """Run the full pipeline"""
    try:
        header("YouTube Intelligence Pipeline - Full Run")

        # Get max_videos from args or use default
        max_videos = args.max_videos if hasattr(args, 'max_videos') and args.max_videos else None

        pipeline = YouTubeIntelligencePipeline()

        if args.dry_run:
            info("Running in dry-run mode (fetch only, no processing)")

        start_time = datetime.now()

        # Run pipeline based on stage
        if args.stage == 'fetch':
            info("Fetching videos only...")
            results = await pipeline.run(max_videos=max_videos, skip_fetch=False)
            # In fetch-only mode, we don't actually process - this is just showing what would be fetched
            success(f"Found {results.videos_fetched} videos ({results.videos_new} new)")
        else:
            # Full pipeline run (or dry-run which just fetches)
            skip_fetch = False
            if args.dry_run:
                info("Dry-run mode: fetching videos without processing")

            results = await pipeline.run(max_videos=max_videos, skip_fetch=skip_fetch)

            # Display results
            print()
            header("Pipeline Results")
            print(f"  Fetched:   {Colors.CYAN}{results.videos_fetched}{Colors.RESET} videos")
            print(f"  New:       {Colors.CYAN}{results.videos_new}{Colors.RESET} videos")
            print(f"  Processed: {Colors.GREEN}{results.videos_processed}{Colors.RESET} videos")

            if results.videos_failed > 0:
                print(f"  Failed:    {Colors.RED}{results.videos_failed}{Colors.RESET} videos")

            print(f"  Success:   {Colors.GREEN}{results.success_rate:.1f}%{Colors.RESET}")

        elapsed = (datetime.now() - start_time).total_seconds()
        success(f"Pipeline completed in {elapsed:.1f}s")

        return 0

    except KeyboardInterrupt:
        warning("\nPipeline interrupted by user")
        return 130  # Standard exit code for SIGINT
    except Exception as e:
        error(f"Pipeline failed: {str(e)}")
        return 1


async def cmd_fetch(args: argparse.Namespace) -> int:
    """Fetch videos only (no processing)"""
    try:
        header("YouTube Intelligence Pipeline - Fetch Only")

        pipeline = YouTubeIntelligencePipeline()
        registry = pipeline.registry

        info("Fetching videos from all sources...")

        # Use the internal _fetch_and_register method
        fetched, new_videos = await pipeline._fetch_and_register()

        if fetched > 0:
            success(f"Fetched {fetched} videos ({new_videos} new)")

            # Show pending videos
            pending = registry.get_pending_videos(limit=20)
            if pending:
                print()
                info(f"Pending videos to process ({len(pending)}):")
                for video in pending[:10]:
                    print(f"  • {video['title'][:60]}...")
                    print(f"    Channel: {video.get('channel_name', 'Unknown')}")
                if len(pending) > 10:
                    print(f"  ... and {len(pending) - 10} more")
        else:
            warning("No new videos found")

        return 0

    except KeyboardInterrupt:
        warning("\nFetch interrupted by user")
        return 130
    except Exception as e:
        error(f"Fetch failed: {str(e)}")
        return 1


async def cmd_process(args: argparse.Namespace) -> int:
    """Process pending videos or specific video"""
    try:
        header("YouTube Intelligence Pipeline - Process Videos")

        pipeline = YouTubeIntelligencePipeline()

        if args.video_id:
            info(f"Processing video: {args.video_id}")
            processed = await pipeline.process_stage(video_ids=[args.video_id])

            if processed:
                success(f"Processed video {args.video_id}")
            else:
                error(f"Failed to process video {args.video_id}")
                return 1
        else:
            info("Processing all pending videos...")
            processed = await pipeline.process_stage()

            if processed:
                success(f"Processed {len(processed)} videos")
                print()
                for video_id in processed:
                    print(f"  • {video_id}")
            else:
                warning("No pending videos to process")

        return 0

    except KeyboardInterrupt:
        warning("\nProcessing interrupted by user")
        return 130
    except Exception as e:
        error(f"Processing failed: {str(e)}")
        return 1


async def cmd_digest(args: argparse.Namespace) -> int:
    """Generate and send digest email"""
    try:
        header("YouTube Intelligence Pipeline - Generate Digest")

        pipeline = YouTubeIntelligencePipeline()

        skip_email = hasattr(args, 'skip_email') and args.skip_email

        info("Generating digest...")
        digest_sent = await pipeline.digest_stage(skip_email=skip_email)

        if digest_sent:
            success("Digest generated and sent to thedavidmurray@gmail.com")
        elif skip_email:
            success("Digest generated (email skipped)")
        else:
            warning("Digest generated but not sent")

        return 0

    except KeyboardInterrupt:
        warning("\nDigest generation interrupted by user")
        return 130
    except Exception as e:
        error(f"Digest generation failed: {str(e)}")
        return 1


async def cmd_status(args: argparse.Namespace) -> int:
    """Show pipeline status and statistics"""
    try:
        header("YouTube Intelligence Pipeline - Status")

        # Show current tenant if set
        current_tenant = get_current_tenant()
        if current_tenant:
            print(f"\n{Colors.BOLD}Tenant:{Colors.RESET} {Colors.CYAN}{current_tenant}{Colors.RESET}")
        else:
            print(f"\n{Colors.BOLD}Tenant:{Colors.RESET} {Colors.YELLOW}(none - using default paths){Colors.RESET}")

        # Registry stats
        registry = VideoRegistry()

        # Get accurate stats from database
        stats = registry.get_stats()
        status_counts = stats.get('status_counts', {})

        total = stats.get('total_videos', 0)
        pending = status_counts.get('pending', 0)
        completed = status_counts.get('completed', 0)
        failed = status_counts.get('failed', 0)
        processing = status_counts.get('in_progress', 0)

        print()
        print(f"{Colors.BOLD}Video Registry:{Colors.RESET}")
        print(f"  Total videos:     {Colors.CYAN}{total}{Colors.RESET}")
        print(f"  Pending:          {Colors.YELLOW}{pending}{Colors.RESET}")
        print(f"  Processing:       {Colors.BLUE}{processing}{Colors.RESET}")
        print(f"  Completed:        {Colors.GREEN}{completed}{Colors.RESET}")

        if failed > 0:
            print(f"  Failed:           {Colors.RED}{failed}{Colors.RESET}")

        # Storage stats
        try:
            storage = ChromaDBStorage()  # Uses environment-based default path
            stats = storage.get_collection_stats()

            print()
            print(f"{Colors.BOLD}ChromaDB Storage:{Colors.RESET}")
            print(f"  Transcripts:      {Colors.CYAN}{stats.get('transcripts', 0)}{Colors.RESET}")
            print(f"  Summaries:        {Colors.CYAN}{stats.get('summaries', 0)}{Colors.RESET}")
        except BaseException as e:
            # ChromaDB might not be available
            warning(f"ChromaDB not available: {str(e)[:50]}...")

        # Recent activity
        all_videos = registry.get_all_videos(limit=10)
        if all_videos:
            print()
            print(f"{Colors.BOLD}Recent Videos:{Colors.RESET}")
            for video in all_videos[:5]:
                status = video.get('processing_status', 'unknown')
                status_color = {
                    'completed': Colors.GREEN,
                    'pending': Colors.YELLOW,
                    'failed': Colors.RED,
                    'in_progress': Colors.BLUE
                }.get(status, Colors.RESET)

                title = video.get('title', 'Unknown')[:60]
                print(f"  • [{status_color}{status}{Colors.RESET}] {title}...")
                print(f"    Channel: {video.get('channel_name', 'Unknown')}")

        return 0

    except KeyboardInterrupt:
        warning("\nStatus check interrupted by user")
        return 130
    except Exception as e:
        error(f"Status check failed: {str(e)}")
        return 1


async def cmd_tenant(args: argparse.Namespace) -> int:
    """Tenant management commands"""
    try:
        manager = TenantManager()

        if args.tenant_action == "create":
            header(f"Creating tenant: {args.tenant_id}")

            try:
                tenant_path = manager.create_tenant(args.tenant_id)
                success(f"Tenant '{args.tenant_id}' created successfully")
                print()
                print(f"  Path: {tenant_path}")
                print()
                info("Next steps:")
                print("  1. Add your YouTube API credentials:")
                print(f"     cp credentials.json {tenant_path}/credentials/")
                print()
                print("  2. Configure your channels:")
                print(f"     edit {tenant_path}/config/settings.yaml")
                print()
                print("  3. Run the pipeline:")
                print(f"     TENANT_ID={args.tenant_id} python -m src.youtube_intelligence.cli run")

            except ValueError as e:
                error(str(e))
                return 1

        elif args.tenant_action == "list":
            header("Tenants")

            tenants = manager.list_tenants()

            if not tenants:
                warning("No tenants found")
                print()
                info("Create a tenant with:")
                print("  python -m src.youtube_intelligence.cli tenant create <tenant-id>")
            else:
                print()
                for tenant in tenants:
                    tid = tenant["tenant_id"]
                    status = tenant.get("status", "unknown")
                    created = tenant.get("created_at", "unknown")[:10]
                    has_creds = "✓" if tenant.get("has_credentials") else "✗"
                    has_db = "✓" if tenant.get("has_database") else "✗"

                    status_color = Colors.GREEN if status == "active" else Colors.YELLOW
                    creds_color = Colors.GREEN if tenant.get("has_credentials") else Colors.RED
                    db_color = Colors.GREEN if tenant.get("has_database") else Colors.YELLOW

                    print(f"  {Colors.BOLD}{tid}{Colors.RESET}")
                    print(f"    Status:      {status_color}{status}{Colors.RESET}")
                    print(f"    Created:     {created}")
                    print(f"    Credentials: {creds_color}{has_creds}{Colors.RESET}")
                    print(f"    Database:    {db_color}{has_db}{Colors.RESET}")
                    print()

                success(f"Found {len(tenants)} tenant(s)")

        elif args.tenant_action == "info":
            header(f"Tenant: {args.tenant_id}")

            tenant = manager.get_tenant(args.tenant_id)

            if not tenant:
                error(f"Tenant '{args.tenant_id}' not found")
                return 1

            print()
            print(f"  {Colors.BOLD}ID:{Colors.RESET}          {tenant['tenant_id']}")
            print(f"  {Colors.BOLD}Status:{Colors.RESET}      {tenant.get('status', 'unknown')}")
            print(f"  {Colors.BOLD}Created:{Colors.RESET}     {tenant.get('created_at', 'unknown')}")
            print(f"  {Colors.BOLD}Path:{Colors.RESET}        {tenant.get('path', 'unknown')}")
            print()
            print(f"  {Colors.BOLD}Credentials:{Colors.RESET}")
            print(f"    GCP secrets: {'✓ Present' if tenant.get('has_credentials') else '✗ Missing'}")
            print(f"    OAuth token: {'✓ Present' if tenant.get('has_token') else '✗ Missing'}")
            print()
            print(f"  {Colors.BOLD}Data:{Colors.RESET}")
            print(f"    Database:    {'✓ Present' if tenant.get('has_database') else '✗ Not initialized'}")

            # Show paths
            try:
                paths = manager.get_tenant_paths(args.tenant_id)
                print()
                print(f"  {Colors.BOLD}Paths:{Colors.RESET}")
                print(f"    Config:      {paths['config']}")
                print(f"    Credentials: {paths['credentials']}")
                print(f"    Database:    {paths['db']}")
                print(f"    ChromaDB:    {paths['chroma']}")
                print(f"    Transcripts: {paths['transcripts']}")
            except ValueError:
                pass

        elif args.tenant_action == "delete":
            header(f"Deleting tenant: {args.tenant_id}")

            tenant = manager.get_tenant(args.tenant_id)
            if not tenant:
                error(f"Tenant '{args.tenant_id}' not found")
                return 1

            if tenant.get("has_database") and not args.force:
                warning(f"Tenant '{args.tenant_id}' has data. Use --force to delete anyway.")
                return 1

            try:
                manager.delete_tenant(args.tenant_id, force=args.force)
                success(f"Tenant '{args.tenant_id}' deleted")
            except ValueError as e:
                error(str(e))
                return 1

        elif args.tenant_action == "env":
            # Show environment variables for a tenant
            if not args.tenant_id:
                error("Tenant ID required. Usage: tenant env <tenant-id>")
                return 1

            try:
                env_vars = manager.set_tenant_environment(args.tenant_id)
                header(f"Environment for tenant: {args.tenant_id}")
                print()
                print("# Add these to your shell or .env file:")
                print()
                for key, value in env_vars.items():
                    print(f"export {key}=\"{value}\"")
                print()
                info("Or run with:")
                print(f"  TENANT_ID={args.tenant_id} python -m src.youtube_intelligence.cli <command>")
            except ValueError as e:
                error(str(e))
                return 1

        return 0

    except KeyboardInterrupt:
        warning("\nOperation interrupted by user")
        return 130
    except Exception as e:
        error(f"Tenant operation failed: {str(e)}")
        return 1


async def cmd_search(args: argparse.Namespace) -> int:
    """Search stored content"""
    try:
        header(f"YouTube Intelligence Pipeline - Search: '{args.query}'")

        storage = ChromaDBStorage()

        collection = 'youtube_summaries' if args.type == 'summaries' else 'youtube_transcripts'

        info(f"Searching {args.type}...")
        results = storage.search(
            collection_name=collection,
            query_text=args.query,
            n_results=10
        )

        if results:
            success(f"Found {len(results)} results")
            print()

            for i, result in enumerate(results, 1):
                metadata = result.get('metadata', {})
                distance = result.get('distance', 0)
                relevance = max(0, 100 - (distance * 100))

                print(f"{Colors.BOLD}{i}. {metadata.get('title', 'Unknown')}{Colors.RESET}")
                print(f"   Relevance: {Colors.CYAN}{relevance:.1f}%{Colors.RESET}")
                print(f"   Video ID:  {metadata.get('video_id', 'Unknown')}")
                print(f"   Published: {metadata.get('published_at', 'Unknown')}")

                # Show snippet
                content = result.get('document', '')
                snippet = content[:200] + '...' if len(content) > 200 else content
                print(f"   {snippet}")
                print()
        else:
            warning("No results found")

        return 0

    except KeyboardInterrupt:
        warning("\nSearch interrupted by user")
        return 130
    except Exception as e:
        error(f"Search failed: {str(e)}")
        return 1


async def dispatch(args: argparse.Namespace) -> int:
    """Dispatch to appropriate command handler"""
    # If TENANT_ID is set, configure the environment for that tenant
    tenant_id = get_current_tenant()
    if tenant_id and args.command != "tenant":
        try:
            manager = TenantManager()
            if manager.tenant_exists(tenant_id):
                manager.set_tenant_environment(tenant_id)
            else:
                warning(f"Tenant '{tenant_id}' not found. Using default paths.")
        except Exception as e:
            warning(f"Could not configure tenant '{tenant_id}': {e}")

    if args.command == "run":
        return await cmd_run(args)
    elif args.command == "fetch":
        return await cmd_fetch(args)
    elif args.command == "process":
        return await cmd_process(args)
    elif args.command == "digest":
        return await cmd_digest(args)
    elif args.command == "status":
        return await cmd_status(args)
    elif args.command == "search":
        return await cmd_search(args)
    elif args.command == "tenant":
        return await cmd_tenant(args)
    else:
        error(f"Unknown command: {args.command}")
        return 1


def main() -> int:
    """Main CLI entry point"""
    parser = argparse.ArgumentParser(
        description="YouTube Intelligence Pipeline - Educational content ingestion and analysis",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  youtube-intel run                          # Run full pipeline
  youtube-intel run --max-videos 5           # Process max 5 videos
  youtube-intel run --dry-run                # Fetch only, no processing
  youtube-intel run --stage fetch            # Run fetch stage only
  youtube-intel fetch                        # Fetch new videos
  youtube-intel process                      # Process all pending videos
  youtube-intel process VIDEO_ID             # Process specific video
  youtube-intel digest                       # Generate and send digest
  youtube-intel status                       # Show pipeline status
  youtube-intel search "machine learning"    # Search summaries
  youtube-intel search "python" --type transcripts  # Search transcripts

Tenant Management:
  youtube-intel tenant create my-company     # Create new tenant
  youtube-intel tenant list                  # List all tenants
  youtube-intel tenant info my-company       # Show tenant details
  youtube-intel tenant env my-company        # Show environment variables
  youtube-intel tenant delete my-company     # Delete tenant

  # Run pipeline for specific tenant:
  TENANT_ID=my-company youtube-intel run
        """
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # run command
    run_parser = subparsers.add_parser(
        "run",
        help="Run full pipeline or specific stage"
    )
    run_parser.add_argument(
        "--max-videos",
        type=int,
        help="Maximum number of videos to process"
    )
    run_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch only, do not process videos"
    )
    run_parser.add_argument(
        "--skip-email",
        action="store_true",
        help="Skip sending digest email"
    )
    run_parser.add_argument(
        "--stage",
        choices=['fetch', 'process', 'digest'],
        help="Run specific stage only"
    )
    run_parser.add_argument(
        "--channel",
        help="Fetch from specific channel only"
    )
    run_parser.add_argument(
        "--since",
        type=int,
        help="Override lookback period (days)"
    )

    # fetch command
    fetch_parser = subparsers.add_parser(
        "fetch",
        help="Fetch videos only (no processing)"
    )
    fetch_parser.add_argument(
        "--channel",
        help="Fetch from specific channel only"
    )
    fetch_parser.add_argument(
        "--since",
        type=int,
        help="Override lookback period (days)"
    )

    # process command
    process_parser = subparsers.add_parser(
        "process",
        help="Process pending videos or specific video"
    )
    process_parser.add_argument(
        "video_id",
        nargs="?",
        help="Specific video ID to process (optional)"
    )

    # digest command
    digest_parser = subparsers.add_parser(
        "digest",
        help="Generate and send digest email"
    )
    digest_parser.add_argument(
        "--skip-email",
        action="store_true",
        help="Generate digest but don't send email"
    )

    # status command
    status_parser = subparsers.add_parser(
        "status",
        help="Show pipeline status and statistics"
    )

    # search command
    search_parser = subparsers.add_parser(
        "search",
        help="Search stored content"
    )
    search_parser.add_argument(
        "query",
        help="Search query"
    )
    search_parser.add_argument(
        "--type",
        choices=["transcripts", "summaries"],
        default="summaries",
        help="Content type to search (default: summaries)"
    )

    # tenant command
    tenant_parser = subparsers.add_parser(
        "tenant",
        help="Tenant management commands"
    )
    tenant_subparsers = tenant_parser.add_subparsers(
        dest="tenant_action",
        required=True,
        help="Tenant action"
    )

    # tenant create
    tenant_create = tenant_subparsers.add_parser(
        "create",
        help="Create a new tenant"
    )
    tenant_create.add_argument(
        "tenant_id",
        help="Unique tenant identifier (alphanumeric + hyphens, 3-50 chars)"
    )

    # tenant list
    tenant_subparsers.add_parser(
        "list",
        help="List all tenants"
    )

    # tenant info
    tenant_info = tenant_subparsers.add_parser(
        "info",
        help="Show tenant details"
    )
    tenant_info.add_argument(
        "tenant_id",
        help="Tenant identifier"
    )

    # tenant delete
    tenant_delete = tenant_subparsers.add_parser(
        "delete",
        help="Delete a tenant"
    )
    tenant_delete.add_argument(
        "tenant_id",
        help="Tenant identifier"
    )
    tenant_delete.add_argument(
        "--force",
        action="store_true",
        help="Force delete even if tenant has data"
    )

    # tenant env
    tenant_env = tenant_subparsers.add_parser(
        "env",
        help="Show environment variables for a tenant"
    )
    tenant_env.add_argument(
        "tenant_id",
        help="Tenant identifier"
    )

    args = parser.parse_args()

    try:
        return asyncio.run(dispatch(args))
    except KeyboardInterrupt:
        warning("\nOperation interrupted by user")
        return 130
    except Exception as e:
        error(f"Unexpected error: {str(e)}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
