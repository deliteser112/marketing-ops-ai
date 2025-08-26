"""
Main Orchestrator - Marketing Ops AI Agent with isolation and graceful degradation.

This module implements the main orchestration layer that coordinates all components
of the Marketing Ops AI Agent architecture with robust error handling and isolation.

Architecture Flow:
IMAP Inbox → Email Service → Classifier → CRM Enrichment → Drafter → REST API
               ↓             ↓           ↓                 ↓
          Error Logs    Retry Logic  Fallback         Graceful Storage
"""

import os
import time
import argparse
import requests
import datetime
import signal
import sys
import json
import logging
from typing import Dict, Any, Optional, Set
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

# Import our services and agents with enhanced error handling
from services.email_service import EmailService, EmailIngestionError
from services.crm_service import get_user_data, get_crm_service
from agents.classifier import classify, get_classifier, ClassificationError
from agents.drafter import draft, get_drafter, DraftingError

# Configure logging with improved formatting
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('logs/agent.log', mode='a') if os.path.exists('logs') else logging.NullHandler()
    ]
)
logger = logging.getLogger(__name__)


class EmailProcessingError(Exception):
    """Custom exception for email processing errors."""
    pass


class OrchestrationStats:
    """Track orchestration statistics for monitoring."""
    
    def __init__(self):
        self.emails_processed = 0
        self.emails_failed = 0
        self.classification_errors = 0
        self.drafting_errors = 0
        self.api_errors = 0
        self.start_time = datetime.datetime.utcnow()
    
    def log_success(self):
        """Log successful email processing."""
        self.emails_processed += 1
    
    def log_failure(self):
        """Log failed email processing."""
        self.emails_failed += 1
    
    def log_classification_error(self):
        """Log classification error."""
        self.classification_errors += 1
    
    def log_drafting_error(self):
        """Log drafting error."""
        self.drafting_errors += 1
    
    def log_api_error(self):
        """Log API storage error."""
        self.api_errors += 1
    
    def get_summary(self) -> Dict[str, Any]:
        """Get statistics summary."""
        runtime = datetime.datetime.utcnow() - self.start_time
        total_emails = self.emails_processed + self.emails_failed
        success_rate = (self.emails_processed / max(total_emails, 1)) * 100
        
        return {
            "runtime_seconds": runtime.total_seconds(),
            "emails_processed": self.emails_processed,
            "emails_failed": self.emails_failed,
            "success_rate_percent": round(success_rate, 2),
            "classification_errors": self.classification_errors,
            "drafting_errors": self.drafting_errors,
            "api_errors": self.api_errors
        }


def setup_signal_handlers(stats: OrchestrationStats):
    """Setup graceful shutdown signal handlers with statistics."""
    def signal_handler(sig, frame):
        logger.info('Received interrupt signal. Shutting down gracefully...')
        logger.info(f"Final statistics: {stats.get_summary()}")
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)


@retry(
    stop=stop_after_attempt(5), 
    wait=wait_exponential(multiplier=1, max=60),
    retry=retry_if_exception_type((requests.RequestException, requests.Timeout))
)
def post_to_api(payload: Dict[str, Any], api_url: str) -> requests.Response:
    """Post payload to API with enhanced retry logic and error handling."""
    try:
        logger.debug(f"Posting to API: {api_url}")
        response = requests.post(api_url, json=payload, timeout=30)
        response.raise_for_status()
        logger.debug(f"API response: {response.status_code}")
        return response
    except requests.Timeout:
        logger.warning("API request timed out")
        raise
    except requests.RequestException as e:
        logger.error(f"API request failed: {e}")
        raise


def process_email_with_isolation(
    email: Dict[str, Any], 
    mock_api_url: str, 
    dry_run: bool = False, 
    processed_ids: Optional[Set[str]] = None,
    stats: Optional[OrchestrationStats] = None
) -> bool:
    """
    Process a single email through the pipeline with component isolation and graceful degradation.
    
    Each agent runs independently; failure in one step does not crash the loop.
    Implements graceful degradation where minimal error information is still logged.
    
    Args:
        email (Dict[str, Any]): Email data with email_id, sender, subject, body
        mock_api_url (str): URL for the API storage endpoint
        dry_run (bool): If True, print JSON instead of posting to API
        processed_ids (Optional[Set[str]]): Set of already processed email IDs for idempotency
        stats (Optional[OrchestrationStats]): Statistics tracker
        
    Returns:
        bool: True if successful, False otherwise
    """
    email_id = email.get("email_id", "unknown")
    sender = email.get("sender", "unknown")
    subject = email.get("subject", "")[:50]
    
    # Initialize processing state
    processing_state = {
        "email_id": email_id,
        "received_at": email.get("received_at") or datetime.datetime.utcnow().isoformat() + "Z",
        "sender": sender,
        "subject": email.get("subject", ""),
        "status": "processing",
        "errors": []
    }
    
    # Check for idempotency
    if processed_ids and email_id in processed_ids:
        logger.info(f"Email {email_id} already processed, skipping...")
        return True
    
    logger.info(f"Processing email from {sender}: {subject}...")
    
    try:
        # === STEP 1: EMAIL CLASSIFICATION (Isolated) ===
        classification = None
        try:
            logger.info(f"  → Classifying email {email_id}...")
            classification = classify(email["body"])
            processing_state["classification"] = classification
            logger.info(f"  → Classification: {classification}")
        except (ClassificationError, Exception) as e:
            logger.error(f"  → Classification failed for {email_id}: {e}")
            processing_state["errors"].append(f"Classification error: {str(e)}")
            if stats:
                stats.log_classification_error()
            # Graceful degradation: use default classification
            classification = "MARKETPLACE_PROJECT_INQUIRY"
            processing_state["classification"] = classification
            logger.warning(f"  → Using fallback classification: {classification}")
        
        # === STEP 2: CRM ENRICHMENT (Isolated) ===
        crm_data = None
        try:
            logger.info(f"  → Enriching with CRM data for {sender}...")
            crm_data = get_user_data(sender)
            processing_state["crm_data"] = crm_data or {}
            if crm_data:
                logger.info(f"  → Found CRM data for {crm_data.get('name', 'Unknown')} from {crm_data.get('company', 'Unknown')}")
            else:
                logger.info("  → No CRM data found")
        except Exception as e:
            logger.error(f"  → CRM enrichment failed for {email_id}: {e}")
            processing_state["errors"].append(f"CRM error: {str(e)}")
            # Graceful degradation: continue without CRM data
            crm_data = None
            processing_state["crm_data"] = {}
            logger.warning("  → Continuing without CRM data")
        
        # === STEP 3: REPLY DRAFTING (Isolated) ===
        draft_output = None
        try:
            logger.info(f"  → Drafting reply for {email_id}...")
            draft_output = draft(email["body"], classification, crm_data)
            processing_state["summary"] = draft_output["summary"]
            processing_state["draft_reply"] = draft_output["draft"]
            logger.info(f"  → Draft summary: {draft_output['summary'][:100]}...")
        except (DraftingError, Exception) as e:
            logger.error(f"  → Drafting failed for {email_id}: {e}")
            processing_state["errors"].append(f"Drafting error: {str(e)}")
            if stats:
                stats.log_drafting_error()
            # Graceful degradation: create minimal draft
            draft_output = {
                "summary": f"Email from {sender} regarding {classification.lower().replace('_', ' ')}",
                "draft": "Thank you for your email. We have received your message and will respond shortly."
            }
            processing_state["summary"] = draft_output["summary"]
            processing_state["draft_reply"] = draft_output["draft"]
            logger.warning("  → Using fallback draft")
        
        # === STEP 4: PREPARE FINAL PAYLOAD ===
        processing_state["status"] = "completed" if not processing_state["errors"] else "completed_with_errors"
        
        # === STEP 5: STORAGE/OUTPUT LAYER (Isolated) ===
        if dry_run:
            logger.info("  → DRY RUN - Would send to API:")
            logger.info("=" * 60)
            logger.info(json.dumps(processing_state, indent=2))
            logger.info("=" * 60)
        else:
            try:
                logger.info(f"  → Sending {email_id} to API...")
                post_to_api(processing_state, mock_api_url)
                logger.info(f"  → ✓ Successfully stored {email_id}")
            except Exception as e:
                logger.error(f"  → API storage failed for {email_id}: {e}")
                processing_state["errors"].append(f"API error: {str(e)}")
                processing_state["status"] = "failed"
                if stats:
                    stats.log_api_error()
                
                # Last resort: try to send minimal error info
                try:
                    minimal_payload = {
                        "email_id": email_id,
                        "status": "failed",
                        "error": f"Processing failed: {str(e)}",
                        "received_at": processing_state["received_at"],
                        "sender": sender
                    }
                    post_to_api(minimal_payload, mock_api_url)
                    logger.warning(f"  → Sent minimal error info for {email_id}")
                except Exception:
                    logger.error(f"  → Failed to send even minimal error info for {email_id}")
                    if stats:
                        stats.log_failure()
                    return False
        
        # Mark as processed for idempotency
        if processed_ids is not None:
            processed_ids.add(email_id)
        
        # Update statistics
        if stats:
            if processing_state["status"] in ["completed", "completed_with_errors"]:
                stats.log_success()
            else:
                stats.log_failure()
        
        success = processing_state["status"] != "failed"
        logger.info(f"  → {'✓ Completed' if success else '✗ Failed'} processing {email_id}")
        return success
        
    except Exception as e:
        # Catastrophic failure - should be rare with isolation
        logger.error(f"  → Catastrophic failure processing {email_id}: {e}")
        processing_state["status"] = "catastrophic_failure"
        processing_state["errors"].append(f"Catastrophic error: {str(e)}")
        
        if stats:
            stats.log_failure()
        
        # Last-ditch effort to record the failure
        if not dry_run:
            try:
                minimal_payload = {
                    "email_id": email_id,
                    "status": "catastrophic_failure",
                    "error": str(e),
                    "received_at": processing_state["received_at"],
                    "sender": sender
                }
                post_to_api(minimal_payload, mock_api_url)
            except Exception:
                logger.error(f"  → Could not record catastrophic failure for {email_id}")
        
        return False


# Legacy function for backward compatibility
def process_email(email, mock_api_url, dry_run=False, processed_ids=None):
    """Legacy wrapper for process_email_with_isolation."""
    return process_email_with_isolation(email, mock_api_url, dry_run, processed_ids)


def main():
    """
    Enhanced main application loop with comprehensive error handling and monitoring.
    
    Implements the complete Marketing Ops AI Agent orchestration with:
    - Component isolation and graceful degradation
    - Comprehensive statistics and monitoring
    - Robust error handling and recovery
    - Idempotency and connection resilience
    """
    # Parse command line arguments
    parser = argparse.ArgumentParser(
        description="Marketing Ops AI Agent - Email Processing System with Enhanced Orchestration",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python main.py                      # Normal operation
    python main.py --dry-run            # Test mode (print JSON, don't POST)
    python main.py --poll-interval 60   # Check every 60 seconds
    python main.py --stats-interval 300 # Log stats every 5 minutes
        """
    )
    
    parser.add_argument(
        "--dry-run", 
        action="store_true", 
        help="Print JSON output instead of POSTing to API"
    )
    
    parser.add_argument(
        "--poll-interval",
        type=int,
        default=None,
        help="Override poll interval in seconds (default: 30)"
    )
    
    parser.add_argument(
        "--stats-interval",
        type=int,
        default=300,
        help="Statistics logging interval in seconds (default: 300)"
    )
    
    parser.add_argument(
        "--max-emails-per-batch",
        type=int,
        default=10,
        help="Maximum emails to process in one batch (default: 10)"
    )
    
    args = parser.parse_args()
    
    # Initialize statistics tracking
    stats = OrchestrationStats()
    
    # Setup signal handlers for graceful shutdown with stats
    setup_signal_handlers(stats)
    
    # Load configuration from environment
    mock_api_url = os.getenv("MOCK_API_URL", "http://localhost:5000/store_draft")
    poll_interval = args.poll_interval or int(os.getenv("POLL_INTERVAL_SEC", "30"))
    
    # Enhanced startup logging
    logger.info("=" * 80)
    logger.info("Marketing Ops AI Agent - Enhanced Orchestrator Starting Up")
    logger.info("=" * 80)
    logger.info(f"Mode: {'DRY RUN' if args.dry_run else 'NORMAL'}")
    logger.info(f"API URL: {mock_api_url}")
    logger.info(f"Poll Interval: {poll_interval} seconds")
    logger.info(f"Stats Interval: {args.stats_interval} seconds")
    logger.info(f"Max Emails per Batch: {args.max_emails_per_batch}")
    logger.info(f"LLM Provider: {os.getenv('LLM_PROVIDER', 'openai')}")
    logger.info("=" * 80)
    
    if args.dry_run:
        logger.info("🧪 DRY RUN MODE: Will print JSON instead of sending to API")
    else:
        logger.info("🚀 NORMAL MODE: Will process emails and send to API")
        
        # Test API connectivity with enhanced error handling
        try:
            health_url = mock_api_url.replace('/store_draft', '/health')
            response = requests.get(health_url, timeout=5)
            if response.status_code == 200:
                logger.info("✓ API server is reachable")
            else:
                logger.warning(f"⚠ API server returned status: {response.status_code}")
        except Exception as e:
            logger.warning(f"⚠ Cannot reach API server: {e}")
            logger.info("  Options to start the API:")
            logger.info("    - FastAPI Mock: python api/mock_server.py")
            logger.info("    - Full FastAPI: python -m uvicorn api.rest_api:app --host 0.0.0.0 --port 8000")
            logger.info("    - Docker: docker-compose up -d")
    
    logger.info("\nPress Ctrl+C to stop gracefully")
    logger.info("-" * 80)
    
    # Initialize services with enhanced error handling
    email_service = None
    try:
        logger.info("Initializing Email Service...")
        email_service = EmailService()
        logger.info("✓ Email service initialized successfully")
    except EmailIngestionError as e:
        logger.error(f"✗ Email service initialization failed: {e}")
        logger.error("  Check your IMAP_* environment variables")
        sys.exit(1)
    except Exception as e:
        logger.error(f"✗ Unexpected error initializing email service: {e}")
        sys.exit(1)
    
    # Initialize component health tracking
    last_stats_log = time.time()
    consecutive_failures = 0
    max_consecutive_failures = 5
    
    # Track processed emails for idempotency
    processed_ids: Set[str] = set()
    
    # Main processing loop with enhanced error handling
    try:
        while True:
            loop_start_time = time.time()
            
            try:
                logger.info(f"\n[{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Starting email check cycle...")
                
                # Check email service connection health
                if not email_service.is_connected():
                    logger.warning("Email service connection lost, attempting reconnect...")
                    email_service.reconnect()
                
                # Fetch new emails with error handling
                emails = []
                try:
                    emails = email_service.get_new_emails()
                    consecutive_failures = 0  # Reset failure counter on success
                except EmailIngestionError as e:
                    logger.error(f"Email ingestion failed: {e}")
                    consecutive_failures += 1
                    if consecutive_failures >= max_consecutive_failures:
                        logger.error(f"Too many consecutive failures ({consecutive_failures}), attempting service restart...")
                        try:
                            email_service.close()
                            email_service = EmailService()
                            consecutive_failures = 0
                            logger.info("✓ Email service restarted successfully")
                        except Exception as restart_error:
                            logger.error(f"Service restart failed: {restart_error}")
                            logger.error("Waiting before retry...")
                            time.sleep(min(poll_interval * 2, 120))
                    continue
                except Exception as e:
                    logger.error(f"Unexpected email fetching error: {e}")
                    consecutive_failures += 1
                    continue
                
                # Process emails
                if not emails:
                    logger.info("  No new emails found")
                else:
                    logger.info(f"  Found {len(emails)} new email(s)")
                    
                    # Batch processing to prevent overwhelming the system
                    emails_to_process = emails[:args.max_emails_per_batch]
                    if len(emails) > args.max_emails_per_batch:
                        logger.warning(f"  Processing only first {args.max_emails_per_batch} emails (batch limit)")
                    
                    # Process each email with isolation
                    for i, email in enumerate(emails_to_process, 1):
                        logger.info(f"  Processing email {i}/{len(emails_to_process)}")
                        
                        success = process_email_with_isolation(
                            email=email,
                            mock_api_url=mock_api_url,
                            dry_run=args.dry_run,
                            processed_ids=processed_ids,
                            stats=stats
                        )
                        
                        if success:
                            logger.info(f"  ✓ Email {email.get('email_id', 'unknown')} processed successfully")
                        else:
                            logger.warning(f"  ✗ Email {email.get('email_id', 'unknown')} processing failed")
                        
                        # Small delay between emails to prevent overwhelming services
                        if i < len(emails_to_process):
                            time.sleep(0.5)
                
                # Log statistics periodically
                if time.time() - last_stats_log >= args.stats_interval:
                    stats_summary = stats.get_summary()
                    logger.info(f"📊 Statistics: {stats_summary}")
                    last_stats_log = time.time()
                
                # Wait before next check with dynamic adjustment
                loop_duration = time.time() - loop_start_time
                sleep_time = max(poll_interval - loop_duration, 1)  # At least 1 second
                
                logger.info(f"  Cycle completed in {loop_duration:.2f}s, waiting {sleep_time:.2f}s before next check...")
                time.sleep(sleep_time)
                
            except KeyboardInterrupt:
                raise  # Re-raise to be caught by outer handler
            except Exception as e:
                logger.error(f"Loop error: {e}")
                consecutive_failures += 1
                retry_delay = min(poll_interval * min(consecutive_failures, 3), 300)  # Max 5 min delay
                logger.info(f"Retrying in {retry_delay} seconds... (failure #{consecutive_failures})")
                time.sleep(retry_delay)
                
    except KeyboardInterrupt:
        logger.info("\n🛑 Shutdown signal received")
    except Exception as e:
        logger.error(f"💥 Unexpected error in main loop: {e}")
    finally:
        # Comprehensive cleanup
        logger.info("🧹 Performing cleanup...")
        
        # Log final statistics
        final_stats = stats.get_summary()
        logger.info(f"📊 Final Statistics: {final_stats}")
        
        # Cleanup email service
        if email_service:
            try:
                email_service.close()
                logger.info("✓ Email service connection closed")
            except Exception as e:
                logger.warning(f"Email service cleanup error: {e}")
        
        # Log processed emails summary
        logger.info(f"📧 Processed {len(processed_ids)} unique emails with idempotency")
        
        logger.info("🏁 Marketing Ops AI Agent orchestrator stopped gracefully")
        logger.info("=" * 80)


if __name__ == "__main__":
    main()
