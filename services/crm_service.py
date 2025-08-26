"""
CRM Enrichment Service - Mock CRM providing user metadata with extensible architecture.

This module implements the third layer of the Marketing Ops AI Agent architecture,
providing user metadata enrichment with support for future extension to real CRM/DB systems.
"""

import logging
from typing import Dict, Optional, Any, List
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
import json

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class CRMContact:
    """
    CRM Contact data structure with comprehensive business information.
    
    Designed to be easily extensible and compatible with real CRM systems.
    """
    name: Optional[str] = None
    company: Optional[str] = None
    past_projects: int = 0
    last_contacted: Optional[str] = None
    industry: Optional[str] = None
    budget_range: Optional[str] = None
    contact_score: int = 50  # 0-100 lead scoring
    preferred_contact_method: str = "email"
    time_zone: Optional[str] = None
    company_size: Optional[str] = None
    decision_maker: bool = False
    notes: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'CRMContact':
        """Create CRMContact from dictionary."""
        return cls(**data)


class CRMEnrichmentService:
    """
    CRM Enrichment Service - Mock CRM with extensible architecture
    
    Features:
    - Structured contact data with business metadata
    - Extensible data model for easy CRM integration
    - Contact scoring and lead qualification
    - Historical interaction tracking
    - Support for future SQL/REST API backends
    """
    
    def __init__(self):
        """Initialize CRM service with mock data."""
        self.contacts = self._initialize_mock_data()
        logger.info(f"Initialized CRM service with {len(self.contacts)} contacts")
    
    def _initialize_mock_data(self) -> Dict[str, CRMContact]:
        """Initialize comprehensive mock CRM data."""
        mock_data = {
            "jane@example.com": CRMContact(
                name="Jane Doe",
                company="Acme Inc.",
                past_projects=2,
                last_contacted="2024-01-15",
                industry="E-commerce",
                budget_range="$20k-$50k",
                contact_score=85,
                preferred_contact_method="email",
                time_zone="EST",
                company_size="51-200 employees",
                decision_maker=True,
                notes="Previous client, excellent communication",
                created_at="2023-06-01",
                updated_at="2024-01-15"
            ),
            "sam@example.com": CRMContact(
                name="Sam Smith",
                company="TechCorp",
                past_projects=0,
                last_contacted=None,
                industry="Software",
                budget_range="$10k-$30k",
                contact_score=60,
                preferred_contact_method="email",
                time_zone="PST",
                company_size="11-50 employees",
                decision_maker=False,
                notes="New lead, interested in web development",
                created_at="2024-02-01",
                updated_at="2024-02-01"
            ),
            "alex@startup.com": CRMContact(
                name="Alex Johnson",
                company="StartupXYZ",
                past_projects=1,
                last_contacted="2024-02-20",
                industry="Fintech",
                budget_range="$5k-$15k",
                contact_score=75,
                preferred_contact_method="phone",
                time_zone="PST",
                company_size="1-10 employees",
                decision_maker=True,
                notes="Completed branding project, looking for website",
                created_at="2023-12-15",
                updated_at="2024-02-20"
            ),
            "maria@enterprise.com": CRMContact(
                name="Maria Garcia",
                company="Enterprise Solutions",
                past_projects=5,
                last_contacted="2024-03-01",
                industry="Enterprise",
                budget_range="$100k+",
                contact_score=95,
                preferred_contact_method="video_call",
                time_zone="EST",
                company_size="1000+ employees",
                decision_maker=True,
                notes="Key enterprise client, multiple ongoing projects",
                created_at="2022-01-10",
                updated_at="2024-03-01"
            ),
            "marketing@techstart.io": CRMContact(
                name="Taylor Kim",
                company="TechStart",
                past_projects=0,
                last_contacted=None,
                industry="Technology",
                budget_range="$15k-$40k",
                contact_score=40,
                preferred_contact_method="email",
                time_zone="CST",
                company_size="11-50 employees",
                decision_maker=False,
                notes="Marketing team contact, needs approval from CEO",
                created_at="2024-03-10",
                updated_at="2024-03-10"
            )
        }
        
        return mock_data
    
    def get_contact(self, email: str) -> Optional[CRMContact]:
        """
        Get CRM contact data for an email address.
        
        Args:
            email (str): Email address to lookup
            
        Returns:
            CRMContact or None: Contact data if found
        """
        if not email or not isinstance(email, str):
            logger.warning(f"Invalid email provided: {email}")
            return None
        
        email_clean = email.strip().lower()
        contact = self.contacts.get(email_clean)
        
        if contact:
            logger.info(f"Found CRM data for {contact.name} at {contact.company}")
            # Update last accessed (in real CRM, this would be tracked)
            return contact
        else:
            logger.info(f"No CRM data found for {email}")
            return None
    
    def get_contact_dict(self, email: str) -> Optional[Dict[str, Any]]:
        """Get contact data as dictionary (legacy compatibility)."""
        contact = self.get_contact(email)
        return contact.to_dict() if contact else None
    
    def add_contact(self, email: str, contact_data: Dict[str, Any]) -> CRMContact:
        """
        Add new contact to CRM (future extension point).
        
        Args:
            email (str): Email address
            contact_data (dict): Contact information
            
        Returns:
            CRMContact: Created contact
        """
        contact = CRMContact.from_dict(contact_data)
        contact.created_at = datetime.utcnow().isoformat()
        contact.updated_at = contact.created_at
        
        self.contacts[email.lower()] = contact
        logger.info(f"Added new contact: {email}")
        return contact
    
    def update_contact(self, email: str, updates: Dict[str, Any]) -> Optional[CRMContact]:
        """
        Update existing contact (future extension point).
        
        Args:
            email (str): Email address
            updates (dict): Fields to update
            
        Returns:
            CRMContact or None: Updated contact
        """
        contact = self.contacts.get(email.lower())
        if not contact:
            return None
        
        # Update fields
        for field, value in updates.items():
            if hasattr(contact, field):
                setattr(contact, field, value)
        
        contact.updated_at = datetime.utcnow().isoformat()
        logger.info(f"Updated contact: {email}")
        return contact
    
    def search_contacts(self, query: str) -> List[CRMContact]:
        """
        Search contacts by name or company (future extension point).
        
        Args:
            query (str): Search query
            
        Returns:
            List[CRMContact]: Matching contacts
        """
        query_lower = query.lower()
        matches = []
        
        for contact in self.contacts.values():
            if (contact.name and query_lower in contact.name.lower()) or \
               (contact.company and query_lower in contact.company.lower()):
                matches.append(contact)
        
        logger.info(f"Search for '{query}' returned {len(matches)} results")
        return matches
    
    def get_high_value_contacts(self, min_score: int = 80) -> List[CRMContact]:
        """Get high-value contacts for priority handling."""
        high_value = [c for c in self.contacts.values() if c.contact_score >= min_score]
        return sorted(high_value, key=lambda x: x.contact_score, reverse=True)
    
    def export_contacts(self) -> str:
        """Export contacts to JSON (for backup/migration)."""
        export_data = {email: contact.to_dict() for email, contact in self.contacts.items()}
        return json.dumps(export_data, indent=2)
    
    def import_contacts(self, json_data: str) -> int:
        """Import contacts from JSON (for migration from other systems)."""
        try:
            data = json.loads(json_data)
            count = 0
            for email, contact_dict in data.items():
                self.contacts[email] = CRMContact.from_dict(contact_dict)
                count += 1
            logger.info(f"Imported {count} contacts")
            return count
        except Exception as e:
            logger.error(f"Import failed: {e}")
            return 0


# Global CRM service instance
_crm_service_instance = None

def get_crm_service() -> CRMEnrichmentService:
    """Get or create CRM service instance."""
    global _crm_service_instance
    if _crm_service_instance is None:
        _crm_service_instance = CRMEnrichmentService()
    return _crm_service_instance


def get_user_data(sender: str) -> Optional[Dict[str, Any]]:
    """
    Legacy function: Get CRM data for a given email sender.
    
    Args:
        sender (str): Email address of the sender
        
    Returns:
        Dict or None: CRM data if found, None otherwise
    """
    crm_service = get_crm_service()
    return crm_service.get_contact_dict(sender)


def get_contact_data(email: str) -> Optional[CRMContact]:
    """
    Get structured CRM contact data.
    
    Args:
        email (str): Email address to lookup
        
    Returns:
        CRMContact or None: Contact object if found
    """
    crm_service = get_crm_service()
    return crm_service.get_contact(email)
