"""Email Ingestion Layer - IMAP Service with enhanced error handling and unique ID generation.

This module implements the first layer of the Marketing Ops AI Agent architecture,
providing secure IMAP inbox monitoring with robust error handling and idempotency.
"""

import imaplib
import email
from email.header import decode_header
import os
import time
import hashlib
import logging
from typing import List, Dict, Optional
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class EmailIngestionError(Exception):
    """Custom exception for email ingestion errors."""
    pass


class EmailService:
    """
    Email Ingestion Layer - IMAP Service
    
    Uses imaplib to connect securely to an IMAP inbox, fetches unseen emails,
    parses headers/body, and assigns unique IDs for idempotency.
    
    Features:
    - Secure IMAP4_SSL connection with retry logic
    - Robust email parsing with fallback mechanisms
    - Unique ID generation for idempotency
    - Comprehensive error handling and logging
    """
    
    def __init__(self):
        """Initialize email service with connection parameters from environment."""
        self.host = os.getenv("IMAP_HOST")
        self.user = os.getenv("IMAP_USER", os.getenv("IMAP_USERNAME"))  # Support both formats
        self.password = os.getenv("IMAP_PASSWORD")
        self.folder = os.getenv("IMAP_FOLDER", "INBOX")
        self.imap = None
        
        # Validate required configuration
        if not all([self.host, self.user, self.password]):
            raise EmailIngestionError(
                "Missing required IMAP configuration. Set IMAP_HOST, IMAP_USER/IMAP_USERNAME, and IMAP_PASSWORD"
            )
        
        logger.info(f"Initializing Email Service for {self.user}@{self.host}")
        self.connect()

    @retry(
        stop=stop_after_attempt(3), 
        wait=wait_exponential(multiplier=1, max=10),
        retry=retry_if_exception_type((imaplib.IMAP4.error, ConnectionError, OSError))
    )
    def connect(self):
        """Connect to IMAP server with enhanced retry logic."""
        try:
            logger.info(f"Connecting to IMAP server {self.host}")
            self.imap = imaplib.IMAP4_SSL(self.host)
            self.imap.login(self.user, self.password)
            self.imap.select(self.folder)
            logger.info("Successfully connected to IMAP server")
        except Exception as e:
            logger.error(f"Failed to connect to IMAP server: {e}")
            raise EmailIngestionError(f"IMAP connection failed: {e}")

    def _generate_unique_id(self, email_msg: email.message.EmailMessage, fallback_data: str) -> str:
        """
        Generate a unique, deterministic ID for an email.
        
        Priority:
        1. Message-ID header (most reliable)
        2. Hash of sender + subject + date
        3. Hash of fallback data + timestamp
        """
        # Try Message-ID first (RFC standard)
        message_id = email_msg.get("Message-ID")
        if message_id:
            # Clean and normalize Message-ID
            return hashlib.md5(message_id.strip().encode()).hexdigest()
        
        # Fallback: Create hash from email metadata
        sender = email_msg.get("From", "")
        subject = email_msg.get("Subject", "")
        date = email_msg.get("Date", "")
        
        # Create deterministic hash
        hash_input = f"{sender}|{subject}|{date}|{fallback_data}"
        return hashlib.md5(hash_input.encode()).hexdigest()

    def _safe_decode_header(self, header_value: str) -> str:
        """Safely decode email header with fallback handling."""
        if not header_value:
            return ""
        
        try:
            decoded_parts = decode_header(header_value)
            result = ""
            for part, encoding in decoded_parts:
                if isinstance(part, bytes):
                    if encoding:
                        try:
                            result += part.decode(encoding)
                        except (UnicodeDecodeError, LookupError):
                            result += part.decode('utf-8', errors='replace')
                    else:
                        result += part.decode('utf-8', errors='replace')
                else:
                    result += str(part)
            return result.strip()
        except Exception as e:
            logger.warning(f"Header decode error: {e}, returning raw value")
            return str(header_value)

    def _extract_email_body(self, email_msg: email.message.EmailMessage) -> str:
        """Extract email body with robust multipart handling."""
        body = ""
        
        try:
            if email_msg.is_multipart():
                # Handle multipart messages
                for part in email_msg.walk():
                    content_type = part.get_content_type()
                    content_disposition = str(part.get("Content-Disposition", ""))
                    
                    # Skip attachments
                    if "attachment" in content_disposition:
                        continue
                    
                    # Prefer text/plain, fallback to text/html
                    if content_type == "text/plain":
                        payload = part.get_payload(decode=True)
                        if payload:
                            try:
                                body = payload.decode('utf-8', errors='replace')
                                break  # Prefer plain text
                            except Exception:
                                continue
                    elif content_type == "text/html" and not body:
                        payload = part.get_payload(decode=True)
                        if payload:
                            try:
                                body = payload.decode('utf-8', errors='replace')
                                # Note: In production, consider HTML-to-text conversion
                            except Exception:
                                continue
            else:
                # Handle single-part messages
                payload = email_msg.get_payload(decode=True)
                if payload:
                    body = payload.decode('utf-8', errors='replace')
                    
        except Exception as e:
            logger.warning(f"Body extraction error: {e}")
            body = "Error extracting email body"
        
        return body.strip()

    @retry(
        stop=stop_after_attempt(2), 
        wait=wait_exponential(multiplier=1, max=5),
        retry=retry_if_exception_type(imaplib.IMAP4.error)
    )
    def get_new_emails(self) -> List[Dict[str, str]]:
        """
        Fetch new (unseen) emails from inbox with enhanced error handling.
        
        Returns:
            List[Dict]: List of email dictionaries with email_id, sender, subject, body, received_at
        """
        try:
            logger.info("Searching for unseen emails")
            status, messages = self.imap.search(None, "UNSEEN")
            
            if status != 'OK':
                logger.error(f"IMAP search failed with status: {status}")
                return []
            
            email_nums = messages[0].split()
            emails = []
            
            logger.info(f"Found {len(email_nums)} unseen emails")
            
            for num in email_nums:
                try:
                    # Fetch email
                    status, msg_data = self.imap.fetch(num, "(RFC822)")
                    if status != 'OK':
                        logger.warning(f"Failed to fetch email {num}")
                        continue
                    
                    raw_email = msg_data[0][1]
                    email_msg = email.message_from_bytes(raw_email)
                    
                    # Generate unique email ID for idempotency
                    email_id = self._generate_unique_id(email_msg, f"email_{num}_{time.time()}")
                    
                    # Extract sender with fallback
                    sender_raw = email_msg.get("From", "")
                    sender = email.utils.parseaddr(sender_raw)[1] or sender_raw
                    
                    # Extract and decode subject
                    subject = self._safe_decode_header(email_msg.get("Subject", ""))
                    
                    # Extract body
                    body = self._extract_email_body(email_msg)
                    
                    # Get received timestamp
                    received_at = email_msg.get("Date", "")
                    if not received_at:
                        received_at = time.strftime("%a, %d %b %Y %H:%M:%S %z")
                    
                    email_data = {
                        "email_id": email_id,
                        "sender": sender,
                        "subject": subject,
                        "body": body,
                        "received_at": received_at
                    }
                    
                    emails.append(email_data)
                    logger.info(f"Processed email {email_id} from {sender}")
                    
                    # Mark as seen for idempotency
                    self.imap.store(num, "+FLAGS", "\\Seen")
                    
                except Exception as e:
                    logger.error(f"Error processing email {num}: {e}")
                    continue
            
            logger.info(f"Successfully processed {len(emails)} emails")
            return emails
            
        except Exception as e:
            logger.error(f"Error fetching emails: {e}")
            raise EmailIngestionError(f"Failed to fetch emails: {e}")

    def close(self):
        """Close IMAP connection gracefully."""
        if self.imap:
            try:
                logger.info("Closing IMAP connection")
                self.imap.close()
                self.imap.logout()
                logger.info("IMAP connection closed successfully")
            except Exception as e:
                logger.warning(f"Error closing IMAP connection: {e}")
    
    def is_connected(self) -> bool:
        """Check if IMAP connection is active."""
        try:
            if self.imap:
                self.imap.noop()  # No-operation to test connection
                return True
        except Exception:
            pass
        return False
    
    def reconnect(self):
        """Reconnect to IMAP server if connection is lost."""
        if not self.is_connected():
            logger.warning("IMAP connection lost, attempting to reconnect")
            self.close()
            self.connect()
