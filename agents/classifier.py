"""
Classification Agent - LLM-powered email classifier with strict deterministic output.

This module implements the second layer of the Marketing Ops AI Agent architecture,
providing deterministic single-token classification into five strict categories.
"""

import logging
from typing import Optional
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from config import get_langchain_llm

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Strict classification categories as defined in the design document
VALID_CATEGORIES = {
    "MARKETPLACE_PROJECT_INQUIRY",
    "AWARDS_SUBMISSION_QUESTION", 
    "SPOTLIGHT_FEATURE_REQUEST",
    "PARTNERSHIP_OPPORTUNITY",
    "SPAM"
}

# Default fallback category for edge cases
DEFAULT_CATEGORY = "MARKETPLACE_PROJECT_INQUIRY"


class ClassificationError(Exception):
    """Custom exception for classification errors."""
    pass


class EmailClassifier:
    """
    Classification Agent - LLM-powered classifier with deterministic output
    
    Features:
    - Enforces strict single-token output from predefined categories
    - Robust error handling with fallback classification
    - Deterministic behavior with comprehensive examples
    - Input validation and sanitization
    """
    
    def __init__(self, llm_provider: Optional[str] = None):
        """Initialize classifier with LLM provider."""
        try:
            self.llm = get_langchain_llm(llm_provider)
            logger.info(f"Initialized EmailClassifier with LLM provider: {llm_provider or 'default'}")
        except Exception as e:
            logger.error(f"Failed to initialize LLM: {e}")
            raise ClassificationError(f"LLM initialization failed: {e}")
        
        # Enhanced classification prompt with stronger enforcement
        self.classifier_prompt = ChatPromptTemplate.from_template("""
You are a STRICT email classifier for DesignRush Marketing Ops. 

CRITICAL INSTRUCTIONS:
1. Return EXACTLY ONE of these category tokens: MARKETPLACE_PROJECT_INQUIRY, AWARDS_SUBMISSION_QUESTION, SPOTLIGHT_FEATURE_REQUEST, PARTNERSHIP_OPPORTUNITY, SPAM
2. NO explanations, NO commentary, NO additional text
3. Output ONLY the category token, nothing else
4. The output must be deterministic and consistent

CLASSIFICATION RULES:

MARKETPLACE_PROJECT_INQUIRY:
- Requests for quotes, proposals, or project estimates
- Website design/development inquiries
- Budget discussions for projects
- Timeline questions for work
Examples: "quote for website", "need e-commerce site", "budget $30k", "project timeline"

AWARDS_SUBMISSION_QUESTION:
- Questions about award submission processes
- Deadline inquiries for awards
- Requirements for award applications
- Award ceremony or recognition questions
Examples: "submit for awards", "award deadline", "how to apply", "2025 awards"

SPOTLIGHT_FEATURE_REQUEST:
- Requests to be featured in showcases
- Portfolio submission for features
- Case study participation requests
- Design spotlight applications
Examples: "feature our work", "spotlight submission", "showcase portfolio", "case study"

PARTNERSHIP_OPPORTUNITY:
- Business partnership proposals
- Collaboration requests
- Joint venture discussions
- Strategic alliance proposals
Examples: "partnership opportunity", "collaborate", "joint venture", "business alliance"

SPAM:
- Obvious spam or scam emails
- Generic marketing pitches
- Suspicious links or offers
- Unrelated promotional content
Examples: "you've won", "click here", "limited time offer", "congratulations winner"

Email to classify:
\"\"\"{email_body}\"\"\"

Category:""")
        
        # Create processing chain
        self.chain = self.classifier_prompt | self.llm | StrOutputParser()
    
    def _validate_and_sanitize_input(self, email_body: str) -> str:
        """Validate and sanitize email input."""
        if not email_body or not isinstance(email_body, str):
            raise ClassificationError("Email body must be a non-empty string")
        
        # Sanitize input - remove excessive whitespace, limit length
        sanitized = email_body.strip()
        if len(sanitized) > 10000:  # Reasonable limit for email content
            logger.warning("Email body truncated due to excessive length")
            sanitized = sanitized[:10000] + "..."
        
        if len(sanitized) < 10:  # Very short emails might be spam
            logger.warning("Very short email detected")
        
        return sanitized
    
    def _validate_output(self, classification: str) -> str:
        """Validate and clean classification output."""
        if not classification:
            logger.warning("Empty classification output, using default")
            return DEFAULT_CATEGORY
        
        # Clean the output - remove whitespace, newlines, etc.
        cleaned = classification.strip().upper()
        
        # Handle common variations and clean up
        cleaned = cleaned.replace('\n', '').replace('\r', '')
        
        # Check if it's a valid category
        if cleaned in VALID_CATEGORIES:
            return cleaned
        
        # Try to find partial matches
        for category in VALID_CATEGORIES:
            if category in cleaned or cleaned in category:
                logger.warning(f"Partial match found, using: {category}")
                return category
        
        # If no valid category found, log warning and use default
        logger.warning(f"Invalid classification '{cleaned}', using default: {DEFAULT_CATEGORY}")
        return DEFAULT_CATEGORY
    
    def classify(self, email_body: str) -> str:
        """
        Classify an email body into predefined categories with strict enforcement.
        
        Args:
            email_body (str): The email content to classify
            
        Returns:
            str: One of the five valid classification category tokens
            
        Raises:
            ClassificationError: If input validation fails or classification completely fails
        """
        try:
            # Validate and sanitize input
            sanitized_email = self._validate_and_sanitize_input(email_body)
            
            logger.info(f"Classifying email (length: {len(sanitized_email)} chars)")
            
            # Perform classification
            raw_classification = self.chain.invoke({"email_body": sanitized_email})
            
            # Validate and clean output
            classification = self._validate_output(raw_classification)
            
            logger.info(f"Email classified as: {classification}")
            return classification
            
        except Exception as e:
            logger.error(f"Classification failed: {e}")
            # Implement graceful degradation - analyze email for basic patterns
            return self._fallback_classification(email_body)
    
    def _fallback_classification(self, email_body: str) -> str:
        """
        Fallback classification using simple keyword matching.
        
        Used when LLM classification fails completely.
        """
        logger.warning("Using fallback classification method")
        
        if not email_body:
            return DEFAULT_CATEGORY
        
        email_lower = email_body.lower()
        
        # Simple keyword-based classification
        spam_keywords = ['congratulations', 'winner', 'click here', 'limited time', 'offer expires']
        if any(keyword in email_lower for keyword in spam_keywords):
            return "SPAM"
        
        award_keywords = ['award', 'submission', 'deadline', 'apply', 'recognition']
        if any(keyword in email_lower for keyword in award_keywords):
            return "AWARDS_SUBMISSION_QUESTION"
        
        spotlight_keywords = ['feature', 'spotlight', 'showcase', 'portfolio', 'case study']
        if any(keyword in email_lower for keyword in spotlight_keywords):
            return "SPOTLIGHT_FEATURE_REQUEST"
        
        partnership_keywords = ['partner', 'collaboration', 'joint', 'alliance', 'cooperate']
        if any(keyword in email_lower for keyword in partnership_keywords):
            return "PARTNERSHIP_OPPORTUNITY"
        
        # Default to project inquiry
        return "MARKETPLACE_PROJECT_INQUIRY"


# Initialize global classifier instance
_classifier_instance = None

def get_classifier(llm_provider: Optional[str] = None) -> EmailClassifier:
    """Get or create classifier instance."""
    global _classifier_instance
    if _classifier_instance is None:
        _classifier_instance = EmailClassifier(llm_provider)
    return _classifier_instance


def classify(email_body: str) -> str:
    """
    Classify an email body into predefined categories - Legacy function for compatibility.
    
    Args:
        email_body (str): The email content to classify
        
    Returns:
        str: Classification category token
    """
    classifier = get_classifier()
    return classifier.classify(email_body)
