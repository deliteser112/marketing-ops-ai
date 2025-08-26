"""
Drafting Agent - LLM-powered reply generator with JSON-only output and CRM-aware responses.

This module implements the fourth layer of the Marketing Ops AI Agent architecture,
generating professional email drafts with strict JSON output and CRM personalization.
"""

import json
import logging
import re
from typing import Dict, Any, Optional
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from config import get_langchain_llm

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class DraftingError(Exception):
    """Custom exception for drafting errors."""
    pass


class EmailDrafter:
    """
    Drafting Agent - LLM-powered reply generator
    
    Features:
    - Enforces strict JSON-only output with two fields: summary and draft
    - CRM-aware personalization based on contact history
    - Category-tailored responses for all classification types
    - Robust error handling with fallback generation
    - Professional tone optimization for DesignRush brand
    """
    
    def __init__(self, llm_provider: Optional[str] = None):
        """Initialize drafter with LLM provider."""
        try:
            self.llm = get_langchain_llm(llm_provider)
            logger.info(f"Initialized EmailDrafter with LLM provider: {llm_provider or 'default'}")
        except Exception as e:
            logger.error(f"Failed to initialize LLM: {e}")
            raise DraftingError(f"LLM initialization failed: {e}")
        
        # Enhanced drafting prompt with stronger JSON enforcement
        self.drafter_prompt = ChatPromptTemplate.from_template("""
You are DesignRush's AI assistant that writes professional email drafts for the Marketing Operations team.

CRITICAL JSON OUTPUT REQUIREMENT:
You MUST return ONLY a valid JSON object with exactly these two keys:
{{"summary": "brief summary", "draft": "email reply draft"}}

NO explanations, NO additional text, NO markdown, ONLY the JSON object.

DRAFTING RULES:

1. SUMMARY (≤30 words):
   - Concise overview of the incoming email's main request/question
   - Professional language, no speculation

2. DRAFT (3-6 sentences):
   - Professional, warm, and helpful tone representing DesignRush
   - Personalize using CRM data when available
   - Include clear next steps/call-to-action
   - Category-specific responses as outlined below

CATEGORY-SPECIFIC GUIDELINES:

MARKETPLACE_PROJECT_INQUIRY:
- Thank for interest in DesignRush services
- If CRM shows past_projects > 0: "We're excited to work with you again!"
- Ask for project details: timeline, budget, specific requirements
- Offer consultation or discovery call
- Mention DesignRush's expertise in their industry (if known)

AWARDS_SUBMISSION_QUESTION:
- Provide helpful submission guidelines
- Mention key deadlines (general timeframes)
- Explain evaluation criteria briefly
- Direct to awards page or contact for detailed info
- Express enthusiasm for their participation

SPOTLIGHT_FEATURE_REQUEST:
- Express interest in featuring their work
- Explain review process and criteria
- Request portfolio/case study materials
- Mention timeline for review and publication
- Thank them for considering DesignRush

PARTNERSHIP_OPPORTUNITY:
- Show genuine interest in collaboration
- Ask for more details about the proposal
- Suggest next steps (call, meeting, detailed proposal)
- Mention DesignRush's partnership values
- Professional but enthusiastic tone

SPAM:
- Polite but firm decline
- Professional and brief
- No engagement with spam content
- Direct to appropriate channels if legitimate business

CRM PERSONALIZATION:
- Use first name if available in CRM data
- Reference company name professionally
- Acknowledge past relationship if past_projects > 0
- Consider their industry and business size
- Respect their preferred contact method when suggesting next steps

INPUT DATA:
Email Content: \"\"\"{email_body}\"\"\"
Classification: {classification}
CRM Data: {crm_json}

JSON Response:""")
        
        # Create processing chain
        self.chain = self.drafter_prompt | self.llm | StrOutputParser()
    
    def _validate_and_sanitize_input(self, email_body: str, classification: str) -> tuple:
        """Validate and sanitize input parameters."""
        if not email_body or not isinstance(email_body, str):
            raise DraftingError("Email body must be a non-empty string")
        
        if not classification or not isinstance(classification, str):
            raise DraftingError("Classification must be a non-empty string")
        
        # Sanitize inputs
        email_clean = email_body.strip()
        if len(email_clean) > 10000:
            logger.warning("Email body truncated for drafting")
            email_clean = email_clean[:10000] + "..."
        
        classification_clean = classification.strip().upper()
        
        return email_clean, classification_clean
    
    def _extract_json_from_response(self, response: str) -> Dict[str, str]:
        """Extract and validate JSON from LLM response."""
        if not response:
            raise DraftingError("Empty response from LLM")
        
        # Clean the response
        response_clean = response.strip()
        
        # Try to extract JSON from response
        json_patterns = [
            r'\{[^{}]*"summary"[^{}]*"draft"[^{}]*\}',  # Basic JSON pattern
            r'\{.*?"summary".*?"draft".*?\}',           # More flexible pattern
        ]
        
        json_match = None
        for pattern in json_patterns:
            match = re.search(pattern, response_clean, re.DOTALL | re.IGNORECASE)
            if match:
                json_match = match.group(0)
                break
        
        if not json_match:
            # If no JSON pattern found, assume entire response is JSON
            json_match = response_clean
        
        try:
            parsed = json.loads(json_match)
            
            # Validate required keys
            if not isinstance(parsed, dict) or "summary" not in parsed or "draft" not in parsed:
                raise ValueError("Invalid JSON structure")
            
            # Validate content
            if not parsed["summary"] or not parsed["draft"]:
                raise ValueError("Empty summary or draft")
            
            # Clean and validate summary length
            summary = str(parsed["summary"]).strip()
            if len(summary.split()) > 35:  # Allow slight flexibility
                logger.warning("Summary exceeds recommended length")
                summary = " ".join(summary.split()[:30]) + "..."
            
            draft = str(parsed["draft"]).strip()
            
            return {"summary": summary, "draft": draft}
            
        except json.JSONDecodeError as e:
            logger.error(f"JSON parsing failed: {e}")
            raise DraftingError(f"Invalid JSON response: {e}")
        except Exception as e:
            logger.error(f"Response validation failed: {e}")
            raise DraftingError(f"Response validation error: {e}")
    
    def _generate_fallback_draft(self, email_body: str, classification: str, crm_data: Optional[Dict]) -> Dict[str, str]:
        """Generate fallback draft using template-based approach."""
        logger.warning("Using fallback draft generation")
        
        # Extract basic info for personalization
        name = None
        company = None
        if crm_data:
            name = crm_data.get("name")
            company = crm_data.get("company")
        
        # Generate summary
        summary = f"Email regarding {classification.lower().replace('_', ' ')}"
        if len(email_body) > 50:
            summary = f"Inquiry about {classification.lower().replace('_', ' ')} - {email_body[:40]}..."
        
        # Generate category-specific draft
        drafts = {
            "MARKETPLACE_PROJECT_INQUIRY": self._draft_project_inquiry(name, company, crm_data),
            "AWARDS_SUBMISSION_QUESTION": self._draft_awards_question(name, company),
            "SPOTLIGHT_FEATURE_REQUEST": self._draft_spotlight_request(name, company),
            "PARTNERSHIP_OPPORTUNITY": self._draft_partnership_opportunity(name, company),
            "SPAM": self._draft_spam_response()
        }
        
        draft = drafts.get(classification, drafts["MARKETPLACE_PROJECT_INQUIRY"])
        
        return {"summary": summary, "draft": draft}
    
    def _draft_project_inquiry(self, name: Optional[str], company: Optional[str], crm_data: Optional[Dict]) -> str:
        """Generate project inquiry draft."""
        greeting = f"Hi {name}," if name else "Hello,"
        company_ref = f" at {company}" if company else ""
        
        past_projects = crm_data.get("past_projects", 0) if crm_data else 0
        if past_projects > 0:
            return f"{greeting}\n\nThank you for reaching out to DesignRush again! We're excited to work with you{company_ref} on another project. Based on our previous collaboration, we understand your quality standards and are ready to deliver exceptional results.\n\nCould you please share more details about your current project needs, including timeline and budget? I'd be happy to schedule a consultation to discuss how we can best support your goals.\n\nBest regards,\nDesignRush Team"
        else:
            return f"{greeting}\n\nThank you for your interest in DesignRush! We're excited about the opportunity to work with you{company_ref}. Our team specializes in creating outstanding design solutions that drive business results.\n\nTo provide you with the most accurate proposal, could you please share more details about your project requirements, timeline, and budget range? I'd be happy to schedule a discovery call to discuss your needs in detail.\n\nBest regards,\nDesignRush Team"
    
    def _draft_awards_question(self, name: Optional[str], company: Optional[str]) -> str:
        """Generate awards submission draft."""
        greeting = f"Hi {name}," if name else "Hello,"
        return f"{greeting}\n\nThank you for your interest in DesignRush awards! We're excited that you're considering submitting your work. Our awards program recognizes outstanding design and innovation across various categories.\n\nSubmissions are typically open from March to August, with evaluations completed by September. Please visit our awards page for detailed submission guidelines, criteria, and deadlines.\n\nFeel free to reach out if you have any specific questions about the submission process. We look forward to seeing your exceptional work!\n\nBest regards,\nDesignRush Awards Team"
    
    def _draft_spotlight_request(self, name: Optional[str], company: Optional[str]) -> str:
        """Generate spotlight feature draft."""
        greeting = f"Hi {name}," if name else "Hello,"
        company_ref = f" and {company}" if company else ""
        return f"{greeting}\n\nThank you for your interest in being featured in DesignRush's spotlight! We're always looking for exceptional work and talented professionals to showcase to our community.\n\nTo consider you{company_ref} for our spotlight, please share your portfolio, case studies, and any specific projects you'd like us to review. Our editorial team typically reviews submissions within 2-3 weeks and will contact you if your work aligns with our feature criteria.\n\nWe appreciate you thinking of DesignRush for showcasing your work!\n\nBest regards,\nDesignRush Editorial Team"
    
    def _draft_partnership_opportunity(self, name: Optional[str], company: Optional[str]) -> str:
        """Generate partnership opportunity draft."""
        greeting = f"Hi {name}," if name else "Hello,"
        company_ref = f" with {company}" if company else ""
        return f"{greeting}\n\nThank you for reaching out about a potential partnership{company_ref}! We're always interested in exploring mutually beneficial collaborations that can provide value to our communities.\n\nCould you please share more details about your partnership proposal, including the scope, expected outcomes, and how you envision our collaboration working? I'd be happy to schedule a call to discuss this opportunity further.\n\nLooking forward to learning more about how we can work together!\n\nBest regards,\nDesignRush Partnerships Team"
    
    def _draft_spam_response(self) -> str:
        """Generate spam response draft."""
        return "Thank you for your message. Unfortunately, this doesn't align with our current business needs. If you have a legitimate business inquiry, please contact us through our official channels on our website.\n\nBest regards,\nDesignRush Team"
    
    def draft(self, email_body: str, classification: str, crm_data: Optional[Dict[str, Any]] = None) -> Dict[str, str]:
        """
        Generate email draft based on content, classification, and CRM data.
        
        Args:
            email_body (str): Original email content
            classification (str): Email classification category
            crm_data (dict, optional): CRM data for the sender
            
        Returns:
            dict: Dictionary with 'summary' and 'draft' keys
            
        Raises:
            DraftingError: If input validation fails or drafting completely fails
        """
        try:
            # Validate and sanitize inputs
            email_clean, classification_clean = self._validate_and_sanitize_input(email_body, classification)
            
            # Prepare CRM data
            crm_json = json.dumps(crm_data) if crm_data else "{}"
            
            logger.info(f"Drafting reply for {classification_clean} (email length: {len(email_clean)} chars)")
            
            # Generate draft using LLM
            response = self.chain.invoke({
                "email_body": email_clean,
                "classification": classification_clean,
                "crm_json": crm_json
            })
            
            # Extract and validate JSON response
            draft_result = self._extract_json_from_response(response)
            
            logger.info(f"Successfully generated draft: {len(draft_result['draft'])} chars")
            return draft_result
            
        except Exception as e:
            logger.error(f"Draft generation failed: {e}")
            # Use fallback generation
            return self._generate_fallback_draft(email_body, classification, crm_data)


# Global drafter instance
_drafter_instance = None

def get_drafter(llm_provider: Optional[str] = None) -> EmailDrafter:
    """Get or create drafter instance."""
    global _drafter_instance
    if _drafter_instance is None:
        _drafter_instance = EmailDrafter(llm_provider)
    return _drafter_instance


def draft(email_body: str, classification: str, crm_data: Optional[Dict[str, Any]] = None) -> Dict[str, str]:
    """
    Legacy function: Draft a reply based on email content, classification, and CRM data.
    
    Args:
        email_body (str): Original email content
        classification (str): Email classification category
        crm_data (dict, optional): CRM data for the sender
        
    Returns:
        dict: Dictionary with 'summary' and 'draft' keys
    """
    drafter = get_drafter()
    return drafter.draft(email_body, classification, crm_data)
